"""Independent receiver for the single-position Audit evidence attachment and its E16."""
import csv
from datetime import datetime
import io

from .addressed import addressed_fields, digest, document, is_digest
from .scoped import fingerprint
from .intake import exact_text, require
from .intake_preview import compare_values, passport_preview


_STEPS = (
    ("prepare", "R03", "prepared"), ("technical_decision", "R06", "substantiated"),
    ("review", "R02", "reviewed"), ("approve", "R05", "approved"),
    ("release", "R05", "issued"), ("accept", "R14", "accepted"),
)


def _timestamp(value):
    try:
        at = datetime.fromisoformat(value.replace("Z", "+00:00")) if exact_text(value) else None
    except ValueError:
        at = None
    require(at and at.tzinfo, "INVALID_TIME", "decisions")
    return at


def _history(evidence, position, revision, source_hash):
    events = evidence.get("decisions")
    require(isinstance(events, list) and len(events) == len(_STEPS), "INCOMPLETE_HISTORY", "decisions")
    previous = "registered"
    ids, actors = set(), {}
    last = None
    for version, (event, (action, role, state)) in enumerate(zip(events, _STEPS), 1):
        require(isinstance(event, dict) and all(exact_text(event.get(k)) for k in (
                "actor", "author", "id", "reason", "ref")), "INVALID_EVENT", version)
        require(event.get("object") == position["package"] and event.get("project") == position["project"]
                and event.get("revision") == revision and event.get("sourceSha256") == source_hash
                and event["ref"] == events[0]["ref"] and event["author"] == events[0]["author"],
                "HISTORY_MISMATCH", version)
        at = _timestamp(event.get("at"))
        require((last is None or last <= at) and event["id"] not in ids
                and type(event.get("version")) is int and event["version"] == version
                and event.get("previous") == previous and event.get("status") == state
                and event.get("role") == role and event.get("action") == action, "INVALID_TRANSITION", version)
        require(actors.setdefault(role, event["actor"]) == event["actor"], "ACTOR_MISMATCH", version)
        previous, last = state, at
        ids.add(event["id"])
    require(len({events[0]["author"], *actors.values()}) == len(actors) + 1, "SELF_APPROVAL", "decisions")
    require(evidence.get("approval") == events[3] and evidence.get("reviewer") == actors["R02"]
            and evidence.get("author") == actors["R03"] and evidence.get("approver") == actors["R05"],
            "ACTOR_MISMATCH", "decisions")
    return events


def _source_rows(raw, expected, name):
    require(type(raw) is bytes and digest(raw) == expected, "DIGEST_MISMATCH", name)
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), delimiter=";", strict=True)
        header = reader.fieldnames
        require(header and all(map(exact_text, header)) and len(header) == len(set(header)), "INVALID_HEADER", name)
        rows = list(reader)
        require(rows and all(None not in r and None not in r.values() for r in rows), "INVALID_RECORD", name)
        return rows
    except (csv.Error, UnicodeError):
        require(False, "INVALID_CSV", name)


def source_history_pin(calendar, tags, previous_evidence, *, calendar_sha256, tags_sha256,
                       previous_sha256, position):
    """Build the local selection from approved DS files and an already reviewed evidence attachment."""
    package = position["package"]
    records = [r for r in _source_rows(calendar, calendar_sha256, "calendar") if r.get("Пакет") == package]
    require(len(records) == 1 and records[0].get("Состояние") == "Принят"
            and exact_text(records[0].get("Подрядчик")), "NOT_APPROVED", "calendar")
    revision = records[0].get("Версия DS")
    require(exact_text(revision), "MISSING_IDENTITY", "calendar")
    rows = _source_rows(tags, tags_sha256, "tags")
    require(all(row.get("Пакет") == package and row.get("Подрядчик") == records[0]["Подрядчик"]
                for row in rows), "SCOPE_MISMATCH", "tags")
    matches = [row for row in rows if row.get("ID") == position["objectId"]]
    require(len(matches) == 1 and all(matches[0].get(k) == position[v] for k, v in (
        ("Тег", "tag"), ("Код", "code"), ("Класс", "classId"), ("GlobalId", "globalId"))),
        "POSITION_MISMATCH", "tags")
    require(type(previous_evidence) is bytes and digest(previous_evidence) == previous_sha256,
            "DIGEST_MISMATCH", "previous")
    old = document(previous_evidence, "previous")
    prior = old.get("reference")
    require(isinstance(prior, dict) and prior.get("kind") == "validated"
            and is_digest(prior.get("manifestSha256")) and old.get("purpose") == "E16"
            and old.get("recipient") == "Handover" and old.get("sourcePackage") == package
            and old.get("projectCode") == position["project"] and old.get("objectId") == position["objectId"]
            and old.get("objectRevision") == position["revision"] and old.get("GlobalId") == position["globalId"],
            "INPUT_MISMATCH", "previous")
    events = _history(old, position, revision, tags_sha256)
    return dict(package=package, revision=revision, tagsSha256=tags_sha256, calendarSha256=calendar_sha256,
                evidenceSha256=previous_sha256, prior=prior, historySha256=fingerprint(events))


def _source_revision(position, evidence, release, source_hash, source_proof=None):
    # The original profile requires identical revisions. Rechecks require an independent local pin.
    if "sourceHistory" not in position and source_proof is None:
        return release["revision"]
    require(isinstance(source_proof, dict) and set(source_proof) == {
        "calendar", "tags", "previous_evidence", "calendar_sha256", "tags_sha256", "previous_sha256"
    }, "MISSING_SOURCE", "source")
    pin = source_history_pin(position=position, **source_proof)
    require(position.get("sourceHistory") == pin, "HISTORY_MISMATCH", "selection")
    require(pin["tagsSha256"] == source_hash and pin["historySha256"] == fingerprint(evidence.get("decisions")),
            "HISTORY_MISMATCH", "source")
    prior = pin.get("prior")
    require(isinstance(prior, dict) and all(prior.get(k) == release[k] for k in ("projectId", "kind", "packageId"))
            and is_digest(prior.get("manifestSha256")) and prior["manifestSha256"] != release["manifestSha256"]
            and all(exact_text(r) and r.isascii() and r.isdecimal() and len(r) <= 16
                    for r in (prior.get("revision"), release["revision"]))
            and int(prior["revision"]) < int(release["revision"]), "INPUT_MISMATCH", "previous")
    return pin["revision"]


def _packets(envelopes, pins, scope, *, model=False):
    from edwall_contracts.package import inspect_package, verify_closure
    from .staging import reference_data

    checked = {}
    flows = ("E04", "E11", "E16", "E17") if model else ("E04", "E11", "E16")
    for purpose in flows:
        require(purpose in envelopes and purpose in pins, "MISSING_PARENT", purpose)
        package = envelopes[purpose]
        pin = pins[purpose]
        inspected = inspect_package(package.manifest, dict(package.files), purpose=purpose,
                                    project_id=pins["E04"]["projectId"], training=True,
                                    expected_scope=scope, expected_manifest_sha256=pin["manifestSha256"])
        require(inspected.synthetic and reference_data(inspected.reference) == pin
                and document(package.manifest, purpose).get("completeness") == "complete",
                "INPUT_MISMATCH", purpose)
        checked[inspected.identity] = inspected
    require(len(verify_closure(inspected, lambda p: checked.get(p.identity), training=True)) == len(flows),
            "MISSING_PARENT", "E16")
    require(document(envelopes["E16"].manifest, "E16").get("inputs") == [pins["E04"], pins["E11"]]
            and document(envelopes["E11"].manifest, "E11").get("inputs") == [pins["E04"]]
            and pins["E11"]["revision"] == pins["E16"]["revision"], "INPUT_MISMATCH", "E16")


def _rows(evidence, position, envelopes, pins, events, corrections):
    files = envelopes["E16"].files
    observed = envelopes["E11"].files
    source = document(observed["data/payload.json"], "E11")
    payload = document(files["data/payload.json"], "E16")
    require("data/review.json" in files, "MISSING_APPROVAL_EVIDENCE", "E16")
    decision = document(files["data/review.json"], "review")
    fields = evidence.get("fields")
    require(isinstance(fields, list) and fields and all(isinstance(f, dict) for f in fields)
            and len(fields) == len(payload["values"]) == len(source["observations"]) == len(source["sourceRevisions"])
            and not payload["links"], "INCOMPLETE_SET", "E16")
    require(evidence.get("decision") == decision and decision.get("outcome") == "publish"
            and decision.get("observationsPin") == pins["E11"] and decision.get("reviewer") == evidence["reviewer"]
            and decision.get("approved") == list(range(len(fields)))
            and all(type(i) is int for i in decision["approved"])
            and _timestamp(decision.get("at")) >= _timestamp(events[3]["at"]), "NOT_APPROVED", "review")
    for i, (fact, obs, ref) in enumerate(zip(payload["values"], source["observations"], source["sourceRevisions"])):
        require(fact["status"] == "agreed" and fact["decisionId"] == decision.get("id")
                and obs["status"] == "checked" and all(fact[k] == obs[k] for k in
                ("objectId", "classId", "propertyId", "value", "unit", "raw")), "OBSERVATION_MISMATCH", i)
        require(fact["evidence"] == dict(inputId=pins["E11"]["packageId"], inputRevision=pins["E11"]["revision"],
                locator=f"data/payload.json#/observations/{i}", fileSha256=digest(observed["data/payload.json"])),
                "SOURCE_MISMATCH", i)
        matches = [field for field in fields if field.get("propertyId") == fact["propertyId"]]
        require(len(matches) == 1, "FIELD_MISMATCH", i)
        field = matches[0]
        require({"unit", "document", "revision", "page", "sha256", "value", "slot"} <= field.keys()
                and field["unit"] == fact["unit"] and field["value"] == fact["value"]
                and ref == {"document": field["document"], "revision": field["revision"], "sha256": field["sha256"]},
                "SOURCE_MISMATCH", i)
        name = f"data/sources/{field['sha256']}.pdf"
        require(name in observed and digest(observed[name]) == field["sha256"]
                and obs["evidence"] == dict(fileSha256=field["sha256"], locator=f"{name}#page={field['page']}"),
                "SOURCE_MISMATCH", i)
        technical = field.get("technicalDecision")
        if technical is not None:
            require(isinstance(technical, dict) and exact_text(technical.get("id")), "DECISION_MISMATCH", i)
            correction = corrections.get(technical["id"])
            require(correction and technical.get("event") == events[1]["id"]
                    and technical.get("actor") == events[1]["actor"]
                    and all(exact_text(technical.get(k)) and technical[k] == correction.get(k)
                            for k in ("reason", "previous", "date", "previousSource")), "DECISION_MISMATCH", i)
        yield dict(slot=field["slot"], propertyId=fact["propertyId"], value=fact["value"], unit=fact["unit"],
                   objectId=fact["objectId"], classId=fact["classId"], tag=position["tag"], globalId=position["globalId"],
                   document=field["document"], edition=field["revision"], page=field["page"], sha256=field["sha256"],
                   correctionId=technical["id"] if technical else None, decisionId=fact["decisionId"],
                   author=evidence["author"], reviewer=evidence["reviewer"], approver=evidence["approver"],
                   at=decision["at"], reason=decision["reason"], status=fact["status"], completed=True)


def receive_audit(envelopes, fields, raw_evidence, *, binding, pins, scope, evidence_sha256,
                  position, source_hash, documents, corrections, primary, source_proof=None):
    """Trust comes from the caller's local review, not from embedded project or actor names."""
    from .e04_draft import DraftE04Trust
    require(binding["e04"] == pins.get("E04") and digest(raw_evidence) == evidence_sha256,
            "DIGEST_MISMATCH", "evidence")
    _packets(envelopes, pins, scope)
    standard = envelopes["E04"]
    ref = binding["e04"]
    trust = DraftE04Trust(ref["projectId"], scope, ref["manifestSha256"])
    _, index = addressed_fields(standard.manifest, standard.files, fields, trust=trust,
                                project_code=binding["projectCode"], attachment_sha256=binding["fieldsSha256"])
    evidence = document(raw_evidence, "evidence")
    require(evidence.get("schema") == "edwall.audit.field-evidence/1" and evidence.get("purpose") == "E16"
            and evidence.get("recipient") == "Handover" and evidence.get("reference") == pins["E16"]
            and evidence.get("e10") == pins.get("E10") and "E10" in pins, "WRONG_PROJECTION", "evidence")
    remote = evidence.get("binding")
    require(isinstance(remote, dict) and exact_text(remote.get("localProjectId"))
            and remote == {**binding, "localProjectId": remote["localProjectId"]}, "INPUT_MISMATCH", "binding")
    names = {"projectCode": "project", "objectRevision": "revision", "GlobalId": "globalId", "sourcePackage": "package"}
    require(all(evidence.get(k) == position[names.get(k, k)] for k in (*names, "tag", "objectId", "code", "classId")),
            "POSITION_MISMATCH", "evidence")
    revision = _source_revision(position, evidence, pins["E16"], source_hash, source_proof)
    events = _history(evidence, position, revision, source_hash)
    rows = _rows(evidence, position, envelopes, pins, events, corrections)
    values = compare_values(binding, index, position, rows, documents, corrections, primary=primary)
    return passport_preview(binding, position, values, audit_hash=pins["E16"]["manifestSha256"],
                            history=events, evidence_hash=evidence_sha256)

