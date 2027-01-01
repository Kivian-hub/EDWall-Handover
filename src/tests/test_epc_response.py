"""The technical receipt, data decision and operations status are independent."""
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from handover.epc_export import archive, csv_bytes, match_selection, offline, sheet, verify_copy
from handover.epc_response import handover, receipt_or_decision
from handover.followup import encode
from handover.intake import IntakeError


def sha(raw):
    return sha256(raw).hexdigest()


def content():
    raw = b"one position"
    manifest = dict(schema="handover.selection/1", project="Test", training=True, fullProject=False,
                    operationalTransfer=False, recipient="client", scope=dict(scopeSha256="a"*64, edition="03"),
                    position={"objectId": "T1"}, files={"data.txt": dict(sha256=sha(raw), size=len(raw))})
    blob = archive({"manifest.json": encode(manifest), "data.txt": raw})
    return blob, manifest


def test_transfer_rejects_mismatch():
    payload, manifest = content()
    assert verify_copy(payload, sha(payload), "Test", "client") == manifest
    for body, who in [(payload+b" ", "client"), (payload, "different")]:
        with pytest.raises(IntakeError):
            verify_copy(body, sha(payload), "Test", who)
    altered = archive({"manifest.json": encode(manifest), "data.txt": b"other", "extra": b"draft"})
    with pytest.raises(IntakeError):
        verify_copy(altered, sha(altered), "Test", "client")


@pytest.mark.parametrize("outcome,expected", [("accepted", "accepted"), ("accepted_with_comments", "accepted"),
                                               ("rejected", "rejected")])
def test_receipt_then_separate_status(outcome, expected):
    blob, manifest = content()
    pin = sha(blob)
    issue = handover(manifest, pin)
    events = {"issue": dict(evidence=dict(E20=issue, archiveSha256=pin))}
    args = dict(recipientId="client", packageSha256=issue["packageSha256"], requestId="r", archiveSha256=pin,
                reason="Review disputed row")
    at = "2026-12-30T18:00:00+00:00"
    receipt = receipt_or_decision("client", "receipt", args, events, at)
    assert receipt["businessDecision"] is None and receipt["E30"]["status"] == "received"
    events["receipt"] = dict(evidence=receipt)
    final = receipt_or_decision("client", "decision", dict(args, outcome=outcome, requestId="s"), events, at)
    assert final["E30"]["status"] == expected and not final["operationalAcceptance"]
    assert final["E30"]["sourceSha256"] == sha(encode(final["E21"]))
    for name in ("recipientId", "packageSha256", "archiveSha256", "outcome"):
        wrong = dict(args, outcome=outcome)
        wrong[name] = "receipt_only"
        with pytest.raises(IntakeError):
            receipt_or_decision("client", "decision", wrong, events, at)


def test_selection_cannot_expand_or_guess():
    policy = dict(unit="1", discipline="D", anchor=dict(tag="Tag", objectId="P"),
                  commissioning=[dict(system="A")])
    assert match_selection(policy, {"unit": "1", "tag": "Tag"})["objectId"] == "P"
    for bad in [{}, {"tag": "*"}, {"project": "X"}, {"unit": "2"}, {"system": "B"}]:
        with pytest.raises(IntakeError):
            match_selection(policy, bad)


def test_escaped_exports():
    rows = [["Name"], ["=A1"], ["<img>"]]
    assert "'=A1" in csv_bytes(rows).decode()
    with ZipFile(BytesIO(sheet(rows))) as z:
        xml = z.read("xl/worksheets/sheet1.xml")
        assert b"<f>" not in xml and b"inlineStr" in xml
    assert b"<img>" not in offline("<img>", "Scope", rows[0], rows[1:])


@pytest.mark.parametrize("altered", ["outcome", "sourceSha256", "request", "reason"])
def test_final_event_revalidated_without_successor(altered):
    from types import SimpleNamespace
    from handover.epc_workflow import Review
    from handover.scoped import fingerprint

    blob, manifest = content()
    pin = sha(blob)
    issue = handover(manifest, pin)
    subject = manifest["scope"]
    review = SimpleNamespace(subject=subject, policy={"recipient": "client"})
    events = {"issue": dict(evidence=dict(E20=issue, archiveSha256=pin))}
    args = dict(action="receipt", subject=subject, reason="Review", recipientId="client",
                packageSha256=issue["packageSha256"], requestId="r", archiveSha256=pin)
    at = "2026-12-30T18:00:00+00:00"
    events["receipt"] = dict(evidence=receipt_or_decision("client", "receipt", args, events, at))
    args.update(action="decision", outcome="accepted", requestId="d")
    mark = fingerprint(["client", args])
    proof = receipt_or_decision("client", "decision", args, events, at)
    event = dict(actor="client", action="decision", at=at, reason="Review", evidence=proof)
    Review.check_event(review, event, events, "d", mark)
    if altered == "outcome":
        proof["E21"]["outcome"] = "rejected"
    elif altered == "sourceSha256":
        proof["E30"]["sourceSha256"] = "0" * 64
    elif altered == "reason":
        event["reason"] = "changed"
    with pytest.raises(IntakeError):
        Review.check_event(review, event, events, "r" if altered == "request" else "d", mark)
