"""Read the addressed Standard requirements projection without changing its bytes."""
from hashlib import sha256
import json
import re
from .intake import exact_text, require, unique_members, reject_constant


def digest(raw):
    return sha256(raw).hexdigest()


def is_digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def document(raw, location):
    require(type(raw) is bytes and 0 < len(raw) <= 32 * 1024**2, "INVALID_INPUT", location)
    try:
        data = json.loads(raw.decode("utf8"), object_pairs_hook=unique_members, parse_constant=reject_constant)
    except (ValueError, RecursionError) as exc:
        from .intake import IntakeError
        raise IntakeError("INVALID_JSON", location) from exc
    require(isinstance(data, dict), "INVALID_INPUT", location)
    return data


def requirements(raw, project, expected_sha256):
    """Independent hash pin is mandatory. The profile alone cannot authorize an issue."""
    require(digest(raw) == expected_sha256, "DIGEST_MISMATCH", "E04")
    data = document(raw, "E04")
    require(data.get("schema") == "edwall.standard.requirements/1" and data.get("purpose") == "E04"
            and data.get("recipient") == "Handover", "WRONG_PROJECTION", "E04")
    require(exact_text(project) and data.get("projectId") == project, "PROJECT_MISMATCH", "E04")
    require(all(exact_text(data.get(k)) for k in ("packageId", "revision")), "MISSING_IDENTITY", "E04")
    sources = data.get("sources")
    require(isinstance(sources, dict) and sources and all(exact_text(k) and is_digest(v)
            for k, v in sources.items()), "MISSING_SOURCE", "E04")
    return data, field_index(data)


def field_index(data):
    classes = data.get("classes")
    require(isinstance(classes, list) and classes, "MISSING_RECORDS", "E04")
    index = {}
    for row in classes:
        require(isinstance(row, dict) and exact_text(row.get("code")) and exact_text(row.get("classId")),
                "UNKNOWN_CLASS", "E04")
        key = row["code"], row["classId"]
        require(key not in index, "DUPLICATE_RECORD", key)
        model = row.get("modelRequired")
        require(model is True or model is False and exact_text(row.get("modelReason")),
                "UNKNOWN_MODEL_APPLICABILITY", key)
        fields = row.get("fields")
        require(isinstance(fields, dict) and fields, "MISSING_RECORDS", key)
        for slot, field in fields.items():
            require(exact_text(slot) and isinstance(field, dict) and exact_text(field.get("propertyId"))
                    and exact_text(field.get("name")) and type(field.get("required")) is bool
                    and "unit" in field and (field["unit"] is None or exact_text(field["unit"])),
                    "INVALID_REQUIREMENT", (*key, slot))
        index[key] = row
    return index


def addressed_fields(manifest, files, attachment, *, trust, project_code, attachment_sha256):
    """Bind the independently pinned extension to the original, CT-3 checked E04."""
    from .e04_draft import inspect_draft_e04

    preview = inspect_draft_e04(manifest, files, trust=trust)
    preview.require_known_applicability()
    require(digest(attachment) == attachment_sha256, "DIGEST_MISMATCH", "fields")
    data = document(attachment, "fields")
    require(data.get("schema") == "edwall.handover.fields/1" and data.get("purpose") == "E04"
            and data.get("recipient") == "Handover" and exact_text(data.get("profileRevision")),
            "WRONG_PROJECTION", "fields")
    ref = preview.reference
    require(exact_text(project_code) and data.get("projectCode") == project_code,
            "PROJECT_MISMATCH", "fields")
    require(data.get("reference") == dict(projectId=ref.project_id, packageId=ref.package_id,
            revision=ref.revision, kind="standard", manifestSha256=ref.sha256), "INPUT_MISMATCH", "fields")
    index = field_index(data)
    slots = {}
    for rule in preview.attributes:
        slots.setdefault(rule["classId"], {})[rule["attributeId"]] = rule["state"]
    geometry = {item["classId"]: item["state"] for item in preview.geometry}
    for (code, class_id), row in index.items():
        requirements_by_id = slots.get(class_id)
        require(requirements_by_id and row["fields"].keys() == requirements_by_id.keys(),
                "FIELD_SET_MISMATCH", (code, class_id))
        for slot, field in row["fields"].items():
            require(field["required"] == (requirements_by_id[slot] == "required"),
                    "FIELD_STATE_MISMATCH", (code, class_id, slot))
        require(class_id in geometry and row["modelRequired"] == (geometry[class_id] == "required"),
                "MODEL_STATE_MISMATCH", (code, class_id))
    return data, index

