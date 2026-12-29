"""Require the installed Contracts wire catalog and the original Audit E18 intake."""

from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile
from pathlib import Path
import json
from urllib.parse import urlencode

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


def request(app, path, body=None, actor="publisher", query=""):
    raw = canonical(body) if body is not None else b""
    env = {"PATH_INFO": "/delivery" + path, "REQUEST_METHOD": "POST" if body is not None else "GET",
           "REMOTE_USER": actor, "QUERY_STRING": query, "wsgi.input": BytesIO(raw), "CONTENT_TYPE": "application/json",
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


def edition(root, recipient="publisher", revision="R1", previous=None, changed=None):
    documents = [{"path": f"Passports/{name}.txt", "objectId": "EQ-007",
                  "dueAt": "2027-02-01T00:00:00Z", "obligation": "Сверить заводскую табличку" if recipient == "second" else "Confirm the nameplate"}
                 for name in ("Motor", "Pump", "Drive")]
    def mutate(release, members):
        release.update(recipientId=recipient, releaseRevision=revision)
        release["scope"]["recipientId"] = recipient
        for row in documents:
            name = row["path"]
            members[name] = name.encode() + (b" corrected" if name == changed else b" original")
    rewrite(root, mutate)
    path = root / "delivery/delivery-plan.json"
    plan = json.loads(path.read_bytes())
    assessment = path.with_name("assessment.json")
    proof = json.loads(assessment.read_bytes())
    proof["scope"]["recipientId"] = recipient
    assessment.write_bytes(canonical(proof))
    plan.update(schema="handover-local-delivery/2", previousPackageSha256=previous, documents=documents,
                assessmentSha256=sha256(assessment.read_bytes()).hexdigest())
    path.write_bytes(canonical(plan))
    return delivery(root)


def issue(app):
    pin = {"packageSha256": app.release["packageSha256"]}
    assert request(app, "/issue", pin, "operator")[0] == 200
    return pin


def decision_form(app, fields, *, legacy=False, language="en", padding=0):
    boundary = "----WebKitFormBoundary123456789ab"
    if legacy:
        body = urlencode(fields).encode()
        media = "application/x-www-form-urlencoded"
    else:
        media = "multipart/form-data; boundary=" + boundary
        parts = []
        for key, value in fields:
            header = f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n'
            parts.append(header.encode() + (value if isinstance(value, bytes) else value.encode()) + b"\r\n")
        body = b"".join(parts) + f"--{boundary}--\r\n".encode()
    if padding:
        # Pad a value, never an unparsed epilogue.
        body = body.replace(b"padding", b"padding" + b" " * (padding - len(body)))
        assert len(body) == padding
    env = {"PATH_INFO": "/delivery/customer", "REQUEST_METHOD": "POST", "REMOTE_USER": "publisher",
           "QUERY_STRING": "lang=" + language, "wsgi.input": BytesIO(body), "CONTENT_TYPE": media,
           "CONTENT_LENGTH": str(len(body))}
    status = []
    answer = b"".join(app(env, lambda line, _: status.append(int(line.split()[0]))))
    return status[0], answer.decode(), env["wsgi.input"].tell()


@pytest.mark.parametrize("note", ["文" * 512, "🔧" * 512, "Код 001 & 002 = + %\r\n次の行"])
def test_customer_form_preserves_unicode(workspace, note):
    app = delivery(workspace)
    activate(app, workspace)
    pin = issue(app)
    fields = [*pin.items(), ("outcome", "accepted_with_comments"), ("notes", note)]
    assert decision_form(app, fields)[0] == 303
    record = json.loads(request(delivery(workspace), "")[1])["decision"]
    assert record["response"]["notes"] == [note.replace("\r\n", "\n")]
    assert decision_form(delivery(workspace), fields)[0] == 303
    assert json.loads(request(delivery(workspace), "")[1])["decision"] == record


@pytest.mark.parametrize("legacy", [False, True])
def test_customer_form_rejects_extra_or_repeated_fields_and_bad_utf8(workspace, legacy):
    app = delivery(workspace)
    activate(app, workspace)
    pin = issue(app)
    fields = [*pin.items(), ("outcome", "accepted"), ("notes", "Révision")]
    before = request(app, "")
    for altered in (fields + [fields[1]], fields + [("event", "approved")], fields[:-1],
                    fields[:-1] + [("notes", b"\xff")], fields[:1] + [fields[1], fields[1]],
                    fields[:-1] + [('notes"; filename="file', "test")]):
        assert decision_form(app, altered, legacy=legacy)[0] == 400
        assert request(app, "") == before
    assert decision_form(app, fields, legacy=legacy)[0] == 303
    assert json.loads(request(app, "")[1])["decision"]["response"]["notes"] == ["Révision"]


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("language", ["ru", "en"])
def test_customer_form_retains_escaped_draft_only_for_current_release(workspace, legacy, language):
    app = edition(workspace)
    activate(app, workspace)
    pin = issue(app)
    note = '001 </textarea><strong>Данные & 90</strong>'
    fields = [*pin.items(), ("outcome", "accepted"), ("notes", note)]
    before = request(app, "")
    code, text, _ = decision_form(app, fields, language=language, legacy=legacy)
    assert code == 400 and 'value="accepted" selected' in text
    assert '001 &lt;/textarea&gt;&lt;strong&gt;Данные &amp; 90&lt;/strong&gt;' in text
    assert note not in text and request(app, "") == before
    stale = [("packageSha256", "0" * 64), *fields[1:]]
    code, text, _ = decision_form(app, stale, language=language, legacy=legacy)
    assert code == 400 and "Данные" not in text and 'value="accepted" selected' not in text
    assert request(app, "") == before


@pytest.mark.parametrize("size", [4095, 4096, 4097])
@pytest.mark.parametrize("legacy", [False, True])
def test_customer_form_byte_boundary(workspace, size, legacy):
    app = delivery(workspace)
    activate(app, workspace)
    fields = [*issue(app).items(), ("outcome", "accepted"), ("notes", "padding")]
    code, _, consumed = decision_form(app, fields, legacy=legacy, padding=size)
    assert (code, consumed) == ((303, size) if size <= 4096 else (400, 0))
    assert bool(json.loads(request(app, "")[1])["decision"]) == (size <= 4096)


@pytest.mark.parametrize("language", ["en", "ru"])
def test_customer_form_counts_characters_before_recording(workspace, language):
    app = delivery(workspace)
    activate(app, workspace)
    pin = issue(app)
    comment = "🧰" * 510 + "001"
    fields = [*pin.items(), ("outcome", "rejected"), ("notes", comment)]
    before = request(app, "")
    code, text, _ = decision_form(app, fields, language=language)
    assert code == 400 and comment in text and 'value="rejected" selected' in text
    assert ("512 символов" if language == "ru" else "512 characters") in text
    assert request(app, "") == before
    assert decision_form(app, fields[:-1] + [("notes", comment[1:])], language=language)[0] == 303
    assert json.loads(request(app, "")[1])["decision"]["response"]["notes"] == [comment[1:]]


def event(app, kind, name=None, actor=None):
    data = dict(packageSha256=app.release["packageSha256"], requestId=kind, event=kind)
    if name:
        data.update(document=name, requestId=kind + "-" + Path(name).stem)
    return request(app, "/event", data, actor or app.release["recipientId"])


def test_recipient_history_isolation_replay_and_withdrawal(workspace):
    first = edition(workspace)
    activate(first, workspace)
    pin = issue(first)
    assert request(first, "/package", actor="second")[0] == 403
    assert event(first, "dispatched", actor="operator")[0] == 200
    assert event(first, "viewed")[0] == 200
    receipt = event(first, "received")
    assert receipt[0] == 200 and event(delivery(workspace), "received") == receipt
    assert json.loads(request(first, "")[1])["decision"] is None
    answer = dict(pin, requestId="reply", outcome="accepted_with_comments", notes=["Replace cover"])
    proof = request(first, "/response", answer)
    assert proof[0] == 200
    second = edition(workspace, "second")
    pin2 = issue(second)
    assert request(second, "/response", answer, "second")[0] == 409
    reply = dict(pin2, requestId="reply", outcome="rejected", notes=["Incorrect"])
    refusal = request(second, "/response", reply, "second")
    assert refusal[0] == 200
    assert request(delivery(workspace), "/response", reply, "second") == refusal
    assert event(second, "withdrawn", actor="second")[0] == 403
    withdrawal = event(second, "withdrawn", actor="operator")
    assert withdrawal[0] == 200
    assert event(delivery(workspace), "withdrawn", actor="operator") == withdrawal
    assert request(second, "/package", actor="second")[0] == 409
    assert request(second, "/response", reply, "second")[0] == 409
    assert request(first, "/response", answer) == proof
    assert json.loads(request(first, "")[1])["decision"] == json.loads(proof[1])
    assert json.loads(request(second, "")[1])["withdrawn"] is True


def test_selective_reissue_keeps_two_exact_decisions_and_original_archive(workspace):
    first = edition(workspace)
    activate(first, workspace)
    pin = issue(first)
    original = request(first, "/package")[1]
    for doc in ("Motor", "Pump", "Drive"):
        assert event(first, "approved", f"Passports/{doc}.txt")[0] == 200
    second = edition(workspace, revision="R2", previous=pin["packageSha256"], changed="Passports/Pump.txt")
    pin2 = issue(second)
    reopened = delivery(workspace)
    view = json.loads(request(reopened, "")[1])
    assert view["decision"] is None and len(view["history"]) == 2
    assert {row["path"]: row["status"] for row in view["documents"]} == {
        "Passports/Motor.txt": "approved", "Passports/Drive.txt": "approved", "Passports/Pump.txt": "pending"}
    assert view["documents"][0]["sourcePackageSha256"] == pin["packageSha256"]
    assert request(reopened, "/original", query="package=" + pin["packageSha256"]) == (200, original)
    assert request(reopened, "/original", actor="other", query="package=" + pin["packageSha256"])[0] == 403
    assert request(first, "/response", dict(pin, requestId="late", outcome="accepted", notes=[]))[0] == 409
    assert request(first, "/issue", pin, "operator")[0] == 409
    assert request(first, "/package")[0] == 409
    assert request(reopened, "/response", dict(pin2, requestId="all", outcome="accepted", notes=[]))[0] == 409
    sibling = edition(workspace, revision="R3", previous=pin["packageSha256"])
    assert request(sibling, "/issue", dict(packageSha256=sibling.release["packageSha256"]), "operator")[0] == 409
    assert event(reopened, "approved", "Passports/Pump.txt")[0] == 200
    assert request(reopened, "/response", dict(pin2, requestId="all", outcome="accepted", notes=[]))[0] == 200
    assert json.loads(request(reopened, "")[1])["history"][0]["decision"] is None


@pytest.mark.parametrize("damage", ["archive", "event", "recipient", "parent", "receipt", "missing"])
def test_revision_integrity(workspace, damage):
    app = edition(workspace)
    activate(app, workspace)
    old = issue(app)
    assert event(app, "received")[0] == 200
    new = edition(workspace, revision="R2", previous=old["packageSha256"])
    issue(new)

    def mutate(state):
        chain = state["handoverEditions"][app.stream]
        if damage == "archive":
            chain[0]["archive"] = "e30="
        elif damage == "event":
            chain[0]["events"][0]["actor"] = "other"
        elif damage == "recipient":
            chain[0]["issue"]["release"]["recipientId"] = "other"
        elif damage == "parent":
            chain[1]["issue"]["previousPackageSha256"] = None
        elif damage == "receipt":
            chain[0]["events"][0]["proof"]["requestId"] = "other"
        else:
            chain[0]["events"].clear()
        return canonical(state), True

    store = new.receiver.store
    corrupted = store.transact(new.receiver.project_id, "Handover", mutate)
    reopened = delivery(workspace)
    for path in ("", "/package", "/original", "/customer"):
        status, raw = request(reopened, path, query="package=" + old["packageSha256"])
        assert status == 409 and json.loads(raw)["error"] == "DIGEST_MISMATCH"
    assert store.transact(new.receiver.project_id, "Handover", lambda state: (canonical(state), False)) == corrupted


def test_multiple_plans_and_late_permission_change(workspace):
    from handover.server_delivery import DeliveryRoutes
    first = edition(workspace)
    activate(first, workspace)
    second = edition(workspace, "second")
    routes = DeliveryRoutes([first, second])
    assert routes.landing("second", {"delivery-respond"}, "?lang=ru") == "/delivery/customer?lang=ru"
    assert routes.landing("operator", {"delivery-issue", "delivery-read"}, "?lang=en") == (
        "/delivery/dispatch?lang=en&recipient=publisher")
    assert routes.landing("third", {"delivery-respond"}, "") == "/collab"
    status, preview = request(routes, "/dispatch", actor="operator", query="recipient=publisher&lang=en")
    assert status == 200 and b"Issue handover set" in preview and b"recipient=second" in preview
    with pytest.raises(ContractError):
        DeliveryRoutes([first, first])
    for app in (first, second):
        recipient = app.release["recipientId"]
        pin = dict(packageSha256=app.release["packageSha256"])
        assert request(routes, "/issue", pin, "operator", "recipient=" + recipient)[0] == 200
        assert request(routes, "/package", actor=recipient, query="recipient=second") == (200, app.archive)
        status, page = request(routes, "/customer", actor=recipient)
        assert status == 200 and b"COHERENT-E20" not in page and b"Training issue" in page
    assert request(routes, "/package", actor="unknown")[0] == 403
    assert request(routes, "/issue", pin, "operator", "recipient=second&recipient=publisher")[0] == 403
    assert request(routes, "/dispatch", actor="operator", query="recipient=second&lang=ru")[0] == 200
    first.capabilities = lambda name: set()
    for path in ("/customer", "/package", "/original", ""):
        assert request(routes, path, query="recipient=publisher")[0] == 403
    assert event(first, "received")[0] == 403
    assert request(routes, "/package", actor="second") == (200, second.archive)


def test_reissue_after_withdrawal_and_event_conflicts(workspace):
    app = edition(workspace)
    activate(app, workspace)
    pin = issue(app)
    assert event(app, "approved", "Passports/Motor.txt")[0] == 200
    assert event(app, "approved", "Passports/Missing.txt")[0] == 409
    assert event(app, "returned", "Passports/Motor.txt")[0] == 409
    assert request(app, "/event", dict(pin, requestId="approved-Motor", event="viewed"))[0] == 409
    assert event(app, "withdrawn", actor="operator")[0] == 200
    new = edition(workspace, revision="R2", previous=pin["packageSha256"])
    issue(new)
    assert all(r["status"] == "pending" for r in json.loads(request(new, "")[1])["documents"])
    assert request(new, "/original", query="package=" + pin["packageSha256"])[0] == 403


def test_concurrent_reissue_has_one_successor(workspace):
    from concurrent.futures import ThreadPoolExecutor
    first = edition(workspace)
    activate(first, workspace)
    old = issue(first)
    candidates = [edition(workspace, revision=revision, previous=old["packageSha256"]) for revision in ("R2", "R3")]

    def submit(app):
        return request(app, "/issue", dict(packageSha256=app.release["packageSha256"]), "operator")[0]

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(submit, candidates))
    assert sorted(statuses) == [200, 409]
    current = candidates[statuses.index(200)]
    assert len(json.loads(request(current, "")[1])["history"]) == 2


@pytest.mark.parametrize("language,name", [("ru", "Опись.html"), ("en", "Contents.html")])
def test_document_download_and_history_preserve_original_bytes(workspace, language, name):
    first = edition(workspace)
    activate(first, workspace)
    pin = issue(first)["packageSha256"]
    query = f"documents={pin}&lang={language}&theme=dark&ui=eims"
    assert request(first, "/package", actor="second", query=query)[0] == 403
    assert request(first, "/package", query=query + "&documents=" + pin)[0] == 400
    assert request(first, "/package", query=query + "&ui=atlas")[0] == 400
    status, current = request(first, "/package", query=query)
    assert status == 200
    assert request(first, "/package", query=query)[1] == current
    assert request(first, "/package")[1] == first.archive
    with ZipFile(BytesIO(current)) as user, ZipFile(BytesIO(first.archive)) as raw:
        assert set(user.namelist()) == {name, "Passports/Pump.txt", "Passports/Drive.txt", "Passports/Motor.txt"}
        text = user.read(name).decode()
        assert f'lang="{language}"' in text and "R1" in text and pin in text and "publisher" in text
        for path in user.namelist():
            if path != name:
                data = user.read(path)
                assert path in text and data == raw.read(path) and sha256(data).hexdigest() in text
    next_app = edition(workspace, revision="R2", previous=pin, changed="Passports/Pump.txt")
    new = issue(next_app)["packageSha256"]
    assert request(next_app, "/package", query=query)[0] == 409
    old = query + "&package=" + pin
    assert request(next_app, "/original", query=old) == (200, current)
    assert request(next_app, "/original", query=old.replace("documents="+pin, "documents="+new))[0] == 409
    assert request(next_app, "/original", query="package=" + pin)[1] == first.archive
    assert event(next_app, "withdrawn", actor="operator")[0] == 200
    assert request(next_app, "/original", query=old)[0] == 409
    assert request(next_app, "/package", query=query.replace(pin, new))[0] == 409


def test_readable_inventory_handles_old_plan_and_user_filename(workspace):
    from handover.delivery_view import document_copy
    app = delivery(workspace)
    activate(app, workspace)
    pin = issue(app)["packageSha256"]
    status, archive = request(app, "/package", query=f"lang=en&documents={pin}")
    assert status == 200
    with ZipFile(BytesIO(archive)) as raw:
        assert raw.namelist() == ["Contents.html"]
        assert b"DOC-014" in raw.read("Contents.html")
    doc = BytesIO()
    with ZipFile(doc, "w") as raw:
        raw.writestr("contents.HTML", "source")
    release = dict(app.release, files=[dict(path="contents.HTML", sha256=sha256(b"source").hexdigest())],
                   items=[dict(tag="<valve & body>", objectRevision="3")])
    with ZipFile(BytesIO(document_copy(doc.getvalue(), release, False))) as raw:
        assert raw.namelist() == ["Contents (2).html", "contents.HTML"]
        assert raw.read("contents.HTML") == b"source"
        assert b"&lt;valve &amp; body&gt;" in raw.read("Contents (2).html")


@pytest.mark.parametrize("language", ["en", "ru"])
def test_document_report_pins_positions_and_checks_live_permission(workspace, language):
    from hashlib import sha256
    from handover.delivery_view import readiness
    app = edition(workspace)
    activate(app, workspace)
    issue(app)
    def summary():
        view = json.loads(request(app, "")[1])
        visible, data = readiness(view, language == "ru")
        assert visible.encode() in data and b"<form" not in data and b"<script" not in data
        assert data.count(b'<article ') == 3 and data.count(b'href="#document-') == 3
        args = "lang=" + language + "&readiness=" + sha256(data).hexdigest()
        assert request(app, "/customer", query=args) == (200, data)
        assert request(app, "/dispatch", actor="operator", query=args) == (200, data)
        assert request(app, "/customer", actor="second", query=args)[0] == 403
        return args, data
    earlier, pending = summary()
    assert b"0 / 3" in pending
    assert event(app, "approved", "Passports/Motor.txt")[0] == 200
    assert request(app, "/customer", query=earlier)[0] == 409
    current, checked = summary()
    assert b"1 / 3" in checked
    assert request(app, "/customer", query=current + "&" + current)[0] == 400
    assert request(app, "/customer", {}, query=current)[0] == 400
    original = app.capabilities
    try:
        app.capabilities = lambda user: set()
        code, body = request(app, "/customer", query=current)
        assert code == 403 and b"Passports/" not in body
    finally:
        app.capabilities = original
    assert event(app, "withdrawn", actor="operator")[0] == 200
    code, body = request(app, "/customer", query=current)
    assert code == 404 and b"Passports/" not in body
