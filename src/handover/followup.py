"""Review one approved intake scope and prepare draft feedback without altering a source."""
from datetime import timezone
import json

from .addressed import digest
from .decisions import Assessment, Scope, evaluate_decision, require_aware
from .intake import exact_text, require
from .readiness import Position


def review_passport(data, *, at, full_access):
    """The position profile covers the eight tag values only. Other denominators need evidence."""
    if full_access is not True:
        raise PermissionError("A complete local scope is required.")
    p = data["position"]
    key = p["objectId"], p["revision"]
    refs = data["origin"]["references"]
    scope = Scope(data["project"] + "-" + key[0], refs["E16"]["revision"], refs["E04"]["packageId"])
    fields = {f["slot"]: f for f in data["values"]}
    require(len(fields) == len(data["values"]) and fields.keys() == {f"A{i}" for i in range(1, 9)},
            "INCOMPLETE_SET", "position")
    rows = []

    def add(group, name, state, reason=""):
        applies = "unknown" if state == "unknown" else "required"
        rows.append(Assessment(Position(name, group, applies, state == "met", reason), key, state))

    documents = set()
    for k, f in fields.items():
        add("attributes", k, "met")
        documents.add((f["document"], f["edition"]))
    for ref in sorted(documents):
        add("documents", ref, "met")
    add("modelLinks", key, "met" if data["installation"] == "match" else "unmet")
    add("relations", "approved-links", "unknown", "No complete approved relation inventory")
    add("criticalIssues", "closure", "unknown", "No complete critical issue register")
    evaluation = evaluate_decision(rows, "full", scope=scope, at=at, full_scope_access=True)
    return dict(status=evaluation.decision.status, project=data["project"], objectId=key[0],
                revision=key[1], releaseAllowed=evaluation.unconditional_full_export,
                metrics={name: dict(numerator=m.numerator, denominator=m.denominator, known=m.known_denominator,
                                    status=m.status, missing=list(m.missing), unknown=list(m.unknown))
                         for name, m in evaluation.metrics.items()},
                blockers=sorted(evaluation.blockers), reasons=[r.position.reason for r in rows if r.position.reason])


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def feedback(data, purpose, *, actor, reason, at, owner, due, slot=None):
    """Draft CT-3 findings and proposals. The linked detail is part of the hashed inventory."""
    require_aware(at)
    require_aware(due)
    require(purpose in ("E18", "E19", "E24") and due > at and all(map(exact_text, (actor, reason, owner)))
            and actor != owner, "INVALID_REQUEST", "feedback")
    refs = data["origin"]["references"]
    project_id = data["standardProjectId"]
    p = data["position"]
    source = dict(E18="E16", E19="E17", E24="E04")[purpose]
    pin = refs[source]
    require(pin["projectId"] == project_id, "PROJECT_MISMATCH", purpose)
    stamp = lambda v: v.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    detail = dict(objectId=p["objectId"], objectRevision=p["revision"], tag=p["tag"], classId=p["classId"],
                  projectCode=data["project"], parent=pin, owner=owner, dueAt=stamp(due))
    item = dict(subjectId=p["objectId"], actorId=actor, reason=reason)
    if purpose == "E24":
        item.update(subjectId=pin["packageId"], changes=[dict(profile="Handover", fields=[
            dict(slot=r["slot"], propertyId=r["propertyId"], unit=r["unit"]) for r in data["values"]],
            passport=["document", "revision", "page", "sha256", "decisionId", "unit"],
            naming=["projectId", "objectId", "objectRevision"], classId=p["classId"])])
    else:
        item.update(status="open")
        if purpose == "E18":
            chosen = [f for f in data["values"] if f["slot"] == slot]
            require(len(chosen) == 1, "UNKNOWN_FIELD", slot)
            detail.update({k: chosen[0][k] for k in ("slot", "propertyId", "document", "edition", "page",
                                                     "sha256", "decisionId")})
        else:
            detail.update(snapshotSha256=data["origin"]["snapshotSha256"], elementId=p["globalId"],
                          savedView=data["origin"]["snapshot"], requirement="Confirm exact tag and placement")
    files = {"data/payload.json": encode(item), "data/detail.json": encode(detail)}
    manifest = dict(schemaVersion="0.1.0", payloadVersion="0.1.0", profileVersion="0.1.0",
                    kind="proposal" if purpose == "E24" else "finding", producer="edwall-handover",
                    purpose=purpose, projectId=project_id, packageId="HO-" + purpose + "-" + digest(
                        encode([item, detail, stamp(at)]))[:24], revision="01", createdAt=stamp(at),
                    scope=data["project"] + "-RDL", inputs=[pin], completeness="complete", synthetic=True,
                    limitations=["Local training request only. No customer decision or publication."],
                    files=[dict(path=k, bytes=len(v), sha256=digest(v)) for k, v in sorted(files.items())])
    return encode(manifest), files

