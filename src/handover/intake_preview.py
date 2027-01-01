"""Evidence checks for one intake position. The preview grants no delivery rights."""
from datetime import datetime
import json
from .addressed import digest, is_digest
from .intake import exact_text, require


def check_binding(local_project, approvals, supplied, fields, raw_fields, ifc_sha256):
    """The caller supplies trusted, current local approvals, never grants from a file."""
    choices = [a for a in approvals if a.get("active") is True and a.get("localProjectId") == local_project]
    require(len(choices) == 1 and exact_text(local_project), "ACCESS_DENIED", "binding")
    expected = dict(schema="edwall.project-binding/1", localProjectId=local_project,
                    projectCode=fields["projectCode"], e04=fields["reference"],
                    fieldsSha256=digest(raw_fields), ifcSha256=ifc_sha256)
    require(is_digest(ifc_sha256) and supplied == expected and choices[0].get("binding") == expected,
            "INPUT_MISMATCH", "binding")
    return expected


def _decision(row, location):
    require(row.get("status") == "agreed" and row.get("completed") is True, "NOT_APPROVED", location)
    require(all(exact_text(row.get(k)) for k in ("decisionId", "author", "reviewer", "approver", "at", "reason")),
            "MISSING_APPROVAL_EVIDENCE", location)
    require(len({row[k].strip() for k in ("author", "reviewer", "approver")}) == 3,
            "SELF_APPROVAL", location)
    try:
        at = datetime.fromisoformat(row["at"].replace("Z", "+00:00"))
    except ValueError:
        at = None
    require(at and at.tzinfo, "MISSING_APPROVAL_EVIDENCE", location)


def compare_values(binding, index, position, rows, documents, corrections, *, primary):
    """Compare E16 data to pinned E04 and primary evidence, with exact unmodified keys."""
    require(isinstance(position, dict) and all(exact_text(position.get(k)) for k in
            ("objectId", "revision", "tag", "classId", "code", "globalId", "package")),
            "MISSING_IDENTITY", "position")
    require(position.get("project") == binding["projectCode"], "PROJECT_MISMATCH", "position")
    key = position["code"], position["classId"]
    require(key in index, "UNKNOWN_CLASS", key)
    fields = index[key]["fields"]
    seen = set()
    values = []
    for row in rows:
        require(isinstance(row, dict) and exact_text(row.get("slot")), "INVALID_RECORD", "E16")
        slot = row["slot"]
        require(slot not in seen and slot in fields, "INVALID_RECORD_KEY", slot)
        seen.add(slot)
        _decision(row, slot)
        require(all(row.get(k) == position[k] for k in ("objectId", "tag", "globalId", "classId")),
                "POSITION_MISMATCH", slot)
        spec = fields[slot]
        require(row.get("propertyId") == spec["propertyId"] and "unit" in row and row["unit"] == spec["unit"],
                "FIELD_MISMATCH", slot)
        require(exact_text(row.get("value")) and exact_text(row.get("document")) and exact_text(row.get("edition"))
                and type(row.get("page")) is int and row["page"] > 0, "MISSING_SOURCE", slot)
        doc = documents.get((row["document"], row["edition"]))
        require(doc and is_digest(row.get("sha256")) and doc["sha256"] == row["sha256"]
                and row["page"] <= doc["pages"], "SOURCE_MISMATCH", slot)
        evidence = primary.get((position["objectId"], slot))
        require(evidence and all(k in row and row[k] == evidence[k] for k in
                ("value", "document", "edition", "page", "correctionId")), "SOURCE_MISMATCH", slot)
        if row["correctionId"] is not None:
            require(exact_text(row["correctionId"]), "MISSING_APPROVAL_EVIDENCE", slot)
            fix = corrections.get(row["correctionId"])
            require(fix and fix.get("state") == "agreed" and fix.get("role") == "R06"
                    and fix.get("slot") == slot and fix.get("tag") == position["tag"]
                    and fix.get("value") == row["value"] and exact_text(fix.get("previous"))
                    and exact_text(fix.get("reason")), "DECISION_MISMATCH", slot)
        values.append({k: row[k] for k in ("slot", "propertyId", "value", "unit", "document", "edition",
                       "page", "sha256", "decisionId", "correctionId", "author", "reviewer", "approver", "at", "reason")})
        if row["correctionId"] is not None:
            values[-1]["previous"] = fix["previous"]
            values[-1]["correctionReason"] = fix["reason"]
            values[-1]["previousSource"] = fix.get("previousSource")
            values[-1]["correctionDate"] = fix.get("date")
    require(values and all(not f["required"] or slot in seen for slot, f in fields.items()),
            "INCOMPLETE_SET", "E16")
    return sorted(values, key=lambda r: r["slot"])


def passport_preview(binding, position, values, *, audit_hash, model_hash=None, installation=None,
                     history=(), evidence_hash=None, origin=None):
    """Return a single-position preview only. No receipt, no decision, no inferred E17."""
    require(is_digest(audit_hash) and (model_hash is None or is_digest(model_hash)), "DIGEST_MISMATCH", "preview")
    require(bool(model_hash) == bool(installation), "MODEL_STATE_MISMATCH", "preview")
    payload = {"project": binding["projectCode"], "standardProjectId": binding["e04"]["projectId"],
               "standard": binding["e04"]["manifestSha256"], "audit": audit_hash,
               "model": model_hash, "installation": installation,
               "position": {k: position[k] for k in ("objectId", "tag", "classId", "revision", "globalId", "package")},
               "values": values, "history": list(history), "evidence": evidence_hash, "origin": origin}
    # Hash the exact UTF-8 payload string so a browser need not canonicalize JSON.
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return {"format": "edwall.handover.preview/1", "payload": body, "sha256": digest(body.encode())}

