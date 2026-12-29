"""Recipient-specific revision chains for the opt-in local delivery plan.

The archive and events are committed in the same SQLite transaction. The event
order is the order of commit, never the operator's clock or a sorted revision.
"""
from base64 import b64decode, b64encode
from copy import copy
from hashlib import sha256
import json

from edwall_contracts.projection import ID, SHA, _match
from tectum.contracts.validation import ContractError, require, utc


def fingerprint(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def verify_documents(issue):
    release = issue["release"]
    paths = {row["path"] for row in release["files"]} - {"e04.json", "e16.json", "e17.json"}
    objects = {row["objectId"] for row in release["items"]}
    documents = issue["documents"]
    parent = issue["previousPackageSha256"]
    require(parent is None or _match(parent, SHA), "delivery.previous", "previous package checksum")
    require(type(documents) is list and 0 < len(documents) == len(paths),
            "delivery.documents", "all issued documents")
    for doc in documents:
        require(type(doc) is dict and doc.keys() == {"path", "objectId", "dueAt", "obligation"}
                and isinstance(doc["path"], str) and doc["path"] in paths
                and isinstance(doc["objectId"], str) and doc["objectId"] in objects
                and isinstance(doc["obligation"], str) and 0 < len(doc["obligation"].strip()) <= 512,
                "delivery.document", "one named document for a registered object")
        paths.remove(doc["path"])
        utc(doc["dueAt"], "delivery.dueAt")


def compare_documents(issue, previous):
    release = issue["release"]
    files = {row["path"]: row["sha256"] for row in release["files"]}
    objects = {row["objectId"]: row for row in release["items"]}
    old = {row["path"]: row for row in previous["documents"]} if previous else {}
    result = []
    for doc in issue["documents"]:
        # Carry only explicit, unconditional item decisions with unchanged evidence.
        # A new standard, publication, policy, exception or obligation needs review.
        path = doc["path"]
        basis = fingerprint([doc, files[path], objects[doc["objectId"]], release["scope"],
                             release["exceptions"], issue["inputs"], issue["policySha256"]])
        prior = old.get(path)
        same = prior is not None and prior["basis"] == basis
        keep = same and prior["status"] == "approved" and not previous["withdrawn"]
        result.append(dict(doc, basis=basis, sha256=files[path],
                           change="unchanged" if same else "changed" if prior else "new",
                           status="approved" if keep else "pending",
                           sourcePackageSha256=prior["sourcePackageSha256"] if keep else None))
    return result


OPERATOR = {"dispatched", "withdrawn"}
ITEM = {"approved", "returned"}
CUSTOMER = {"viewed", "received"} | ITEM


def validate_event(data):
    require(type(data) is dict and isinstance(data.get("event"), str)
            and data["event"] in OPERATOR | CUSTOMER and _match(data.get("requestId"), ID),
            "delivery.event", "a known action and request identifier")
    keys = {"event", "requestId", "packageSha256"}
    if data["event"] in ITEM:
        keys.add("document")
        require(isinstance(data.get("document"), str), "delivery.document", "a document path")
    require(data.keys() == keys, "delivery.event", "exact action fields")
    return data


def apply_event(app, view, actor, data, at):
    utc(at, "delivery.event.time")
    pin = app.release["packageSha256"]
    kind = data.get("event", "decision")
    require(not view["withdrawn"] and data["packageSha256"] == pin,
            "delivery.event", "current issue", "STATE_CONFLICT")
    require(isinstance(actor, str) and 0 < len(actor.strip()) <= 80 and
            ((kind in OPERATOR) == (actor != app.release["recipientId"])),
            "delivery.actor", "authorized sender or recipient", "ACCESS_DENIED")
    proof = dict(packageSha256=pin, event=kind, actorId=actor, recordedAt=at, requestId=data["requestId"])
    if kind == "decision":
        app.validate_request(data, "/delivery/response")
        require(view["decision"] is None, "delivery.response", "one decision", "IDEMPOTENCY_CONFLICT")
        if data["outcome"] == "accepted":
            require(all(row["status"] == "approved" for row in view["documents"]),
                    "delivery.documents", "all documents approved", "STATE_CONFLICT")
        if data["outcome"] == "accepted_with_comments":
            require(data["notes"] and all(row["status"] != "returned" for row in view["documents"]),
                    "delivery.documents", "state conditions and resolve returned documents", "STATE_CONFLICT")
        proof = view["decision"] = app.response_evidence(data, at)
    else:
        validate_event(data)
        if kind in ITEM:
            row = next((r for r in view["documents"] if r["path"] == data["document"]), None)
            require(row is not None and row["status"] == "pending" and view["decision"] is None,
                    "delivery.document", "undecided issued document", "STATE_CONFLICT")
            row.update(status=kind, sourcePackageSha256=pin)
            proof.update(document=row["path"], basis=row["basis"])
        else:
            require(not view[kind], "delivery.event", "one record per action", "IDEMPOTENCY_CONFLICT")
            view[kind] = True
            if kind in {"dispatched", "received"}:
                proof["deliveryStatus"] = app.status(kind, app.archive_sha, data["requestId"], at)
    view["events"].append(proof)
    return proof


def initial_view():
    return dict(issue=None, decision=None, documents=[], removed=[], events=[], withdrawn=False,
                viewed=False, dispatched=False, received=False)


def recover(app, chain):
    """Recompute item status from pinned originals. Never trust a cached approval."""
    previous, views, revisions = None, [], set()
    try:
        require(type(chain) is list, "delivery.chain")
        for record in chain:
            require(type(record) is dict and record.keys() == {"archive", "issue", "events", "seal"}
                    and type(record["events"]) is list and record["seal"] == fingerprint(
                        [record["issue"], record["events"]]), "delivery.journal")
            issue = record["issue"]
            prior = copy(app)
            prior.archive = b64decode(record["archive"], validate=True)
            prior.archive_sha = sha256(prior.archive).hexdigest()
            prior.release = prior.read_release()
            release = prior.release
            prior.key = "/".join(release[k] for k in ("releaseId", "releaseRevision", "recipientId"))
            require(issue["archiveSha256"] == prior.archive_sha and release == issue["release"]
                    and release["releaseId"] == app.release["releaseId"]
                    and release["recipientId"] == app.release["recipientId"]
                    and release["releaseRevision"] not in revisions
                    and issue["previousPackageSha256"] == (previous["issue"]["release"]["packageSha256"]
                                                           if previous else None), "delivery.chain")
            revisions.add(release["releaseRevision"])
            verify_documents(issue)
            prior.issue_record = {k: issue[k] for k in app.issue_record}
            prior.check_history({"issue": issue})
            view = initial_view()
            view.update(issue=issue, documents=compare_documents(issue, previous))
            if previous:
                paths = {row["path"] for row in view["documents"]}
                view["removed"] = [r["path"] for r in previous["documents"] if r["path"] not in paths]
            ids = set()
            for entry in record["events"]:
                identity = entry["request"]["requestId"]
                require(identity not in ids, "delivery.requestId")
                ids.add(identity)
                proof = apply_event(prior, view, entry["actor"], entry["request"], entry["time"])
                require(entry["proof"] == proof, "delivery.proof")
            previous = view
            views.append(view)
    except (TypeError, ValueError, KeyError, AttributeError, RecursionError) as exc:
        raise ContractError("DIGEST_MISMATCH", "delivery.history", "intact issue and event chain") from exc
    return views


def operation(app, state, path, actor, data):
    ledger = state.get("handoverEditions", {})
    require(type(ledger) is dict, "delivery.journal", "stored ledger", "DIGEST_MISMATCH")
    chain = ledger.get(app.stream, [])
    history = recover(app, chain)
    head = history[-1] if history else None
    pin = app.release["packageSha256"]
    previous = head["issue"]["release"]["packageSha256"] if head else None
    current = pin == previous
    if current:
        app.check_history({"issue": head["issue"]})
        app.check_contents(state)
    else:
        require(app.issue_record["previousPackageSha256"] == previous and all(
            row["issue"]["release"]["releaseRevision"] != app.release["releaseRevision"] for row in history),
            "delivery.previous", "next revision of current release", "STALE_REVISION")
    if path == "/delivery":
        return dict(head if current else initial_view(), schema="handover-local-delivery/2", history=history), False
    if path == "/delivery/issue":
        require(actor != app.release["recipientId"], "delivery.issuer", "separate sender", "ACCESS_DENIED")
        if current:
            require(not head["withdrawn"], "delivery.issue", "active issue", "STATE_CONFLICT")
            return head["issue"], False
        issue = app.prepare(state, actor)
        record = dict(issue=issue, events=[], archive=b64encode(app.archive).decode("ascii"),
                      seal=fingerprint([issue, []]))
        state.setdefault("handoverEditions", {}).setdefault(app.stream, []).append(record)
        return issue, True
    require(current, "delivery.release", "issued release", "DELIVERY_UNAVAILABLE")
    if path in {"/delivery/package", "/delivery/original"}:
        require(not head["withdrawn"], "delivery.package", "active issue", "STATE_CONFLICT")
        if path == "/delivery/package":
            return app.archive, False
        for record, view in zip(chain, history):
            if view["issue"]["release"]["packageSha256"] == data:
                require(not view["withdrawn"] and view["issue"]["policySha256"] == app.receiver.policy_sha256,
                        "delivery.original", "available under current policy", "ACCESS_DENIED")
                return b64decode(record["archive"], validate=True), False
        raise ContractError("DELIVERY_UNAVAILABLE", "delivery.original", "issued archive")
    events = chain[-1]["events"]
    require(not head["withdrawn"] or data.get("event") == "withdrawn", "delivery.issue",
            "active issue", "STATE_CONFLICT")
    for entry in events:
        if entry["request"]["requestId"] == data["requestId"]:
            require(entry["request"] == data and entry["actor"] == actor, "delivery.request",
                    "identical request", "IDEMPOTENCY_CONFLICT")
            return entry["proof"], False
    at = app.clock()
    proof = apply_event(app, head, actor, data, at)
    events.append(dict(actor=actor, time=at, request=data, proof=proof))
    chain[-1]["seal"] = fingerprint([head["issue"], events])
    return proof, True
