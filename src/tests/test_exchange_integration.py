"""Require the installed Contracts wire catalog and the original Audit E18 intake."""

from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile
from pathlib import Path
import json

import pytest

import edwall_contracts.package as package
from tectum.audit.return_intake import validate_return_data_payload

from handover.exchange_out import build_e18_return_data
from handover.server_delivery import RegisteredDelivery, canonical
from handover.server_receive import RegisteredReceiver, reference
from handover.staging import Envelope
from tectum.contracts.validation import ContractError


def test_installed_catalog_matches_pinned_copy():
    pinned = Path(__file__).resolve().parents[2] / "fixtures/contracts/payloads-0.1.3.json"
    assert package.CATALOG == json.loads(pinned.read_bytes())


@pytest.mark.parametrize("subject", [
    {"kind": "attribute", "objectId": "obj-1", "propertyId": "fireRating"},
    {"kind": "relation", "objectId": "obj-1", "relationId": "feeds", "targetId": "obj-2"},
])
def test_e18_audit_return_intake(subject):
    payload = build_e18_return_data(
        release_id="rel-001", release_revision="r1", baseline_id="base-001", baseline_revision="b1",
        subject=subject, reason="Check supplied record", responsible_id="supplier-1",
        due_at="2027-01-15T00:00:00Z", status="open", evidence=["report-1.json"])
    validate_return_data_payload(payload)


def delivery(root):
    policy = root / "http/receive-policy.json"
    project = json.loads(policy.read_bytes())["projectId"]
    def clock():
        return "2026-12-26T16:00:00Z"
    def permissions(actor):
        return {"receive-stage", "receive-read", "receive-activate", "delivery-issue",
                "delivery-read", "delivery-respond"}
    receiver = RegisteredReceiver(root / "receive.sqlite", policy_path=policy, project_id=project,
                                  capabilities=permissions, clock=clock)
    return RegisteredDelivery(root / "delivery/delivery-plan.json", root / "fixtures", receiver, permissions, clock)


def packet(root, flow):
    folder = root / "http" / flow
    raw = (folder / "manifest.json").read_bytes()
    return Envelope(raw, {f["path"]: (folder / f["path"]).read_bytes() for f in json.loads(raw)["files"]})


def activate(app, root):
    receiver = app.receiver
    for flow in ("E04", "E16", "E17"):
        args = dict(expected=reference(app.inputs[flow]), purpose=flow, transfer_id="tx-"+flow, actor="operator")
        parents = {pin: packet(root, purpose) for pin, purpose in receiver.publications.items()
                   if purpose in ("E11", "E04")} if flow == "E16" else {}
        receiver.operations["stage"](packet(root, flow), **args, parents=parents, request_id="stage-"+flow)
        receiver.operations["activate"](**args, request_id="apply-"+flow,
                                        expected_generation=0, idempotency_key="key-"+flow)


def test_retry_checks_resupplied_parent_bytes(workspace):
    app = delivery(workspace)
    activate(app, workspace)
    stage = app.receiver.operations["stage"]
    args = dict(expected=reference(app.inputs["E16"]), purpose="E16", transfer_id="tx-E16",
                actor="operator", request_id="stage-E16")
    pin = next(pin for pin, purpose in app.receiver.publications.items() if purpose == "E11")
    original = packet(workspace, "E11")
    payload = packet(workspace, "E16")
    receipt = stage(payload, **args)
    changed = Envelope(original.manifest, {key: b"{}" for key in original.files})
    with pytest.raises(ContractError, match="staging.parent"):
        stage(payload, parents={pin: changed}, **args)
    assert stage(payload, parents={pin: original}, **args) == receipt


def request(app, path, body=None):
    raw = canonical(body) if body is not None else b""
    env = {"PATH_INFO": "/delivery" + path, "REQUEST_METHOD": "POST" if body is not None else "GET",
           "REMOTE_USER": "publisher", "wsgi.input": BytesIO(raw), "CONTENT_TYPE": "application/json",
           "CONTENT_LENGTH": str(len(raw))}
    states = []
    data = b"".join(app(env, lambda status, headers: states.append(int(status.split()[0]))))
    return states[0], data


@pytest.fixture
def workspace(tmp_path):
    with ZipFile(Path(__file__).resolve().parents[2] / "fixtures/registered-e20.zip") as sample:
        sample.extractall(tmp_path)
    return tmp_path


def rewrite(root, mutate):
    archive = root / "delivery/E20.zip"
    with ZipFile(archive) as z:
        members = {p: z.read(p) for p in z.namelist()}
    release = json.loads(members.pop("E20.json"))
    del release["packageSha256"]
    mutate(release, members)
    release["files"] = [dict(path=k, bytes=len(v), sha256=sha256(v).hexdigest()) for k, v in members.items()]
    release["packageSha256"] = sha256(canonical(release)).hexdigest()
    with ZipFile(archive, "w") as z:
        z.writestr("E20.json", canonical(release))
        for name, raw in members.items():
            z.writestr(name, raw)
    path = root / "delivery/delivery-plan.json"
    plan = json.loads(path.read_bytes())
    plan["archiveSha256"] = sha256(archive.read_bytes()).hexdigest()
    path.write_bytes(canonical(plan))


@pytest.mark.parametrize("operation", ["power", "duplicate", "missing", "decision", "binding"])
def test_disagreement_blocks_issue_and_customer_after_restart(workspace, operation):
    def mutate(release, members):
        rows = release["items"]
        motor = next(row for row in rows if row["objectId"] == "EQ-007")
        if operation == "power":
            motor["properties"][0]["value"] = "110"
        elif operation == "duplicate":
            rows.append(motor)
        elif operation == "missing":
            rows.remove(motor)
        elif operation == "decision":
            motor["properties"][0]["decisionId"] = "changed"
        else:
            motor["bindings"][0]["evidenceId"] = "changed"
    rewrite(workspace, mutate)
    app = delivery(workspace)
    activate(app, workspace)
    pin = dict(packageSha256=app.release["packageSha256"])
    for _ in range(2):
        status, raw = request(app, "/issue", pin)
        assert status == 409 and json.loads(raw)["location"] == "delivery.items"
        assert request(app, "/package")[0] == 404
        assert request(app, "/response", dict(pin, requestId="accepted1", notes=[], outcome="accepted"))[0] == 404
        assert json.loads(request(app, "")[1])["issue"] is None
        app = delivery(workspace)


@pytest.mark.parametrize("mode", ["replace", "omit"])
def test_internal_projection_cannot_be_substituted(workspace, mode):
    def mutate(release, members):
        old = members.pop("e16.json")
        if mode == "replace":
            members["e16.json"] = old.replace(b'"value": 90', b'"value": 110')
    rewrite(workspace, mutate)
    with pytest.raises(ContractError, match="delivery.files"):
        delivery(workspace)


def test_no_download_or_replay_after_stored_bytes_change(workspace):
    app = delivery(workspace)
    activate(app, workspace)
    pin = dict(packageSha256=app.release["packageSha256"])
    issued = request(app, "/issue", pin)
    assert issued[0] == 200
    assert request(app, "/package") == (200, (workspace / "delivery/E20.zip").read_bytes())
    app = delivery(workspace)
    assert request(app, "/issue", pin) == issued
    answer = dict(pin, requestId="accepted1", outcome="accepted", notes=[])
    assert request(app, "/response", answer)[0] == 200
    def damage(state):
        digest = app.inputs["E16"]["manifestSha256"]
        state["handoverStaging"]["packets"][digest]["files"]["data/payload.json"] = "e30="
        return None, True
    app.receiver.store.transact(app.receiver.project_id, "Handover", damage)
    app = delivery(workspace)
    for path, data in (("/package", None), ("/customer", None), ("", None), ("/issue", pin), ("/response", answer)):
        status, raw = request(app, path, data)
        assert status == 409 and json.loads(raw)["error"] == "DIGEST_MISMATCH"


@pytest.mark.parametrize("field", [
    "package", "recipient", "subject", "notes", "outcome", "requestId", "responseHash", "acceptance",
    "statusTime", "transfer", "delivery", "request", "extra", "missingRequest", "missingDecision",
    "mixedRelease", "invalidTime", "malformed",
])
def test_restored_decision_is_bound_to_the_original_issue(workspace, field):
    app = delivery(workspace)
    activate(app, workspace)
    pin = dict(packageSha256=app.release["packageSha256"])
    assert request(app, "/issue", pin)[0] == 200
    answer = dict(pin, requestId="answer", outcome="accepted_with_comments", notes=["Original note"])
    assert request(app, "/response", answer)[0] == 200

    def replace(state):
        record = state["handoverDeliveries"][app.key]
        proof = record["decision"]
        reply = proof["response"]
        status = proof["acceptanceStatus"]
        if field == "package":
            reply["packageSha256"] = "0" * 64
        elif field == "recipient":
            reply["actorId"] = status["recipientId"] = "other"
        elif field == "subject":
            reply["subjectId"] = "foreign"
        elif field == "notes":
            reply["notes"] = ["Wrong note"]
        elif field == "outcome":
            reply["outcome"] = "rejected"
            status["status"] = "rejected"
        elif field == "requestId":
            proof["requestId"] = status["requestId"] = "other-request"
        elif field == "responseHash":
            proof["sha256"] = "0" * 64
        elif field == "acceptance":
            status["status"] = "rejected"
        elif field == "statusTime":
            status["recordedAt"] = "2026-12-28T00:00:00Z"
        elif field == "transfer":
            status["transferId"] = "foreign/R2"
        elif field == "delivery":
            record["issue"]["deliveryStatus"]["sourceSha256"] = "0" * 64
        elif field == "request":
            record["request"]["notes"] = []
        elif field == "extra":
            proof["unexpected"] = True
        elif field == "missingRequest":
            del record["request"]
        elif field == "missingDecision":
            del record["decision"]
        elif field == "mixedRelease":
            record["request"]["packageSha256"] = reply["packageSha256"] = "b" * 64
            reply["subjectId"] = status["releaseId"] = "foreign"
            status["transferId"] = "foreign/R2"
        elif field == "invalidTime":
            reply["recordedAt"] = status["recordedAt"] = "2026-02-30T00:00:00Z"
        else:
            proof["response"] = None
        if field != "responseHash":
            proof["sha256"] = status["sourceSha256"] = sha256(canonical(reply)).hexdigest()
        return canonical(record), True

    damaged = app.receiver.store.transact(app.receiver.project_id, "Handover", replace)
    app = delivery(workspace)
    for path, payload in (("", None), ("/customer", None), ("/package", None), ("/response", answer), ("/issue", pin)):
        status, raw = request(app, path, payload)
        assert status == 409 and json.loads(raw)["error"] == "DIGEST_MISMATCH"
    assert app.receiver.store.transact(app.receiver.project_id, "Handover", lambda state: (
        canonical(state["handoverDeliveries"][app.key]), False), read_only=True) == damaged


@pytest.mark.parametrize("outcome", ["accepted", "accepted_with_comments", "rejected"])
def test_restored_decision_replays_the_original_evidence(workspace, outcome):
    app = delivery(workspace)
    activate(app, workspace)
    pin = dict(packageSha256=app.release["packageSha256"])
    issued = request(app, "/issue", pin)
    # A restored training server may restart with the original --at instant.
    app.clock = lambda: "2026-12-26T15:59:59Z"
    answer = dict(pin, requestId="answer", outcome=outcome, notes=["Original note"])
    response = request(app, "/response", answer)
    assert issued[0] == response[0] == 200
    app = delivery(workspace)
    assert request(app, "/issue", pin) == issued
    assert request(app, "/response", answer) == response
    assert json.loads(request(app, "")[1])["decision"] == json.loads(response[1])
    assert request(app, "/customer")[0] == 200
    assert request(app, "/package")[0] == 200
