"""Validate local HO-1 rehearsal inputs before materializing a register."""

import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256


class IntakeError(ValueError):
    def __init__(self, code, location):
        self.code = code
        self.location = location
        super().__init__(f"{code}: {location}")


@dataclass(frozen=True)
class InputReference:
    flow: str
    project_id: str
    package_id: str
    revision: str
    sha256: str


@dataclass(frozen=True)
class NativePublicationReference:
    e04: InputReference
    package_id: str
    publication_sha256: str

    def profile_fields(self):
        return dict(packageId=self.package_id, revision=self.e04.revision,
                    sha256=self.publication_sha256)


def require(condition, code, location):
    if not condition:
        raise IntakeError(code, location)


def exact_text(value):
    return isinstance(value, str) and bool(value.strip())


def unique_members(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "DUPLICATE_MEMBER", key)
        result[key] = value
    return result


def reject_constant(value):
    raise IntakeError("INVALID_JSON", value)


def read(raw, flow, kind, producer):
    require(type(raw) is bytes, "INVALID_INPUT", flow)
    try:
        data = json.loads(raw, object_pairs_hook=unique_members, parse_float=Decimal,
                          parse_constant=reject_constant)
    except IntakeError:
        raise
    except (ValueError, InvalidOperation, RecursionError) as error:
        raise IntakeError("INVALID_JSON", flow) from error
    require(isinstance(data, dict), "INVALID_INPUT", flow)
    require(data.get("kind") != "delivery", "DELIVERY_BELONGS_TO_AUDIT", flow)
    require(data.get("flow") == flow and data.get("kind") == kind, "WRONG_FLOW", flow)
    require(data.get("format") == "handover-rehearsal/1" and data.get("synthetic") is True,
            "UNSUPPORTED_FORMAT", flow)
    require(data.get("producer") == producer and data.get("state") == "published",
            "WRONG_PROJECTION", flow)
    require(all(exact_text(data.get(key)) for key in ("projectId", "packageId", "revision")),
            "MISSING_IDENTITY", flow)
    ref = InputReference(flow, data["projectId"], data["packageId"], data["revision"],
                         sha256(raw).hexdigest())
    return data, ref


def reference_data(ref):
    return dict(flow=ref.flow, projectId=ref.project_id, packageId=ref.package_id,
                revision=ref.revision, sha256=ref.sha256)


def check_parents(data, ref, *parents):
    require(all(ref.project_id == parent.project_id for parent in parents),
            "PROJECT_MISMATCH", ref.flow)
    require(data.get("inputs") == [reference_data(parent) for parent in parents],
            "INPUT_MISMATCH", ref.flow)


def records(data, name, identity):
    rows = data.get(name)
    require(isinstance(rows, list), "MISSING_RECORDS", name)
    index = {}
    for row in rows:
        require(isinstance(row, dict), "INVALID_RECORD", name)
        key = tuple(row.get(field) for field in identity)
        require(all(exact_text(value) for value in key), "MISSING_IDENTITY", name)
        require(key not in index, "DUPLICATE_RECORD", (name, key))
        index[key] = row
    return index


def check_approval(row, location):
    require(row.get("status") == "approved", "NOT_APPROVED", location)
    require(all(exact_text(row.get(key)) for key in ("decisionId", "evidenceId")),
            "MISSING_APPROVAL_EVIDENCE", location)


def validate_inputs(standard_raw: bytes, audit_raw: bytes,
                    model_raw: bytes | None = None) -> tuple[InputReference, ...]:
    """Pin the validated byte snapshots. The rehearsal format cannot authorize an issue."""
    refs, _, _, _ = checked_snapshot(standard_raw, audit_raw, model_raw)
    return refs


def checked_snapshot(standard_raw, audit_raw, model_raw):
    standard, standard_ref = read(standard_raw, "E04", "standard", "Standard")
    audit, audit_ref = read(audit_raw, "E16", "validated", "Audit")
    check_parents(standard, standard_ref)
    check_parents(audit, audit_ref, standard_ref)

    classes = records(standard, "classes", ("classId",))
    attributes = {key: records(row, "attributes", ("attributeId",))
                  for key, row in classes.items()}
    relation_types = records(standard, "relationTypes", ("relationTypeId",))
    objects = records(audit, "objects", ("objectId", "objectRevision"))
    require(bool(objects), "EMPTY_SCOPE", "E16.objects")
    model_objects = set()
    model_applicability = {}
    for key, row in objects.items():
        class_key = (row.get("classId"),)
        require(exact_text(class_key[0]) and class_key in classes, "UNKNOWN_CLASS", key)
        require(exact_text(row.get("tag")), "MISSING_TAG", key)
        requirement = classes[class_key]
        if requirement.get("model") == "required":
            model_objects.add(key)
            model_applicability[key] = {"status": "required"}
        else:
            require(requirement.get("model") == "not-applicable"
                    and exact_text(requirement.get("modelReason")),
                    "UNKNOWN_MODEL_APPLICABILITY", key)
            model_applicability[key] = {
                "status": "not-applicable", "reason": requirement["modelReason"],
            }
        values = records(row, "values", ("attributeId",))
        for field, value in values.items():
            require(field in attributes[class_key], "UNKNOWN_ATTRIBUTE", (key, field))
            check_approval(value, (key, field))
            approved_value = value.get("value")
            require(type(approved_value) in (int, Decimal, bool) or exact_text(approved_value),
                    "MISSING_OR_INVALID_VALUE", (key, field))

    relations = records(audit, "relations", ("relationId",))
    for key, row in relations.items():
        check_approval(row, key)
        relation_type = row.get("relationTypeId")
        require(exact_text(relation_type) and (relation_type,) in relation_types,
                "UNKNOWN_RELATION_TYPE", key)
        for endpoint in ("source", "target"):
            object_key = (row.get(endpoint + "Id"), row.get(endpoint + "Revision"))
            require(all(exact_text(part) for part in object_key) and object_key in objects,
                    "UNKNOWN_OBJECT_REVISION", (key, endpoint))

    if model_raw is None:
        require(not model_objects, "REQUIRED_MODEL_MISSING", "E17")
        return (standard_ref, audit_ref), audit, None, model_applicability

    model, model_ref = read(model_raw, "E17", "model-release", "3D")
    check_parents(model, model_ref, standard_ref, audit_ref)
    require(exact_text(model.get("modelRevision")), "MISSING_MODEL_REVISION", "E17")
    bindings = records(model, "bindings", ("objectId", "objectRevision", "elementId"))
    covered = set()
    for key, row in bindings.items():
        object_key = key[:2]
        require(object_key in model_objects, "UNEXPECTED_MODEL_OBJECT", key)
        require(row.get("status") == "confirmed" and exact_text(row.get("evidenceId")),
                "UNCONFIRMED_BINDING", key)
        covered.add(object_key)
    require(model_objects == covered, "MODEL_COVERAGE_GAP", sorted(model_objects - covered))
    return (standard_ref, audit_ref, model_ref), audit, model, model_applicability


def from_contracts_validated_e16(
    payload: dict,
    *,
    project_id: str,
    revision: str,
    baseline_id: str,
    object_revision: str = "R01",
    package_id: str = "approved-set",
    inputs: list[dict] | None = None,
    synthetic: bool = True,
) -> dict:
    """Convert a Contracts E16 ``validated`` payload into handover-rehearsal/1 E16.

    Maps flat ``values[]`` (``propertyId``, ``status="agreed"``,
    ``evidence.locator``) and ``links[]`` (``relationId``, ``targetId``,
    ``status="agreed"``, ``evidence.locator``) into Handover's object-grouped
    ``objects[].values[]`` (``attributeId``, ``status="approved"``,
    ``evidenceId``) and ``relations[]``.
    """
    require(isinstance(payload, dict), "INVALID_INPUT", "E16.payload")
    raw_values = payload.get("values")
    raw_links = payload.get("links")
    require(isinstance(raw_values, list), "MISSING_RECORDS", "E16.values")
    require(isinstance(raw_links, list), "MISSING_RECORDS", "E16.links")
    require(all(exact_text(v) for v in (project_id, revision, baseline_id, object_revision, package_id)),
            "MISSING_IDENTITY", "E16")

    objects: dict[str, dict] = {}
    declared_classes: dict[str, str] = {}

    def ensure_object(object_id: str, class_id: str | None = None, tag: str | None = None) -> dict:
        require(exact_text(object_id), "MISSING_IDENTITY", "E16.objectId")
        if exact_text(class_id):
            require(declared_classes.setdefault(object_id, class_id) == class_id,
                    "OBJECT_CLASS_CONFLICT", object_id)
        entry = objects.get(object_id)
        if entry is None:
            entry = {
                "objectId": object_id,
                "objectRevision": object_revision,
                "classId": class_id if exact_text(class_id) else "unknown",
                "tag": tag if exact_text(tag) else object_id,
                "values": [],
            }
            objects[object_id] = entry
        elif entry["classId"] == "unknown" and exact_text(class_id):
            entry["classId"] = class_id
        return entry

    def evidence_id(row: dict, location) -> str:
        evidence = row.get("evidence")
        locator = evidence.get("locator") if isinstance(evidence, dict) else None
        require(exact_text(locator), "MISSING_APPROVAL_EVIDENCE", location)
        return locator

    for idx, row in enumerate(raw_values):
        require(isinstance(row, dict), "INVALID_RECORD", f"E16.values[{idx}]")
        require(row.get("status") == "agreed", "NOT_APPROVED", f"E16.values[{idx}]")
        decision_id = row.get("decisionId")
        require(exact_text(decision_id), "MISSING_APPROVAL_EVIDENCE", f"E16.values[{idx}]")
        ev_id = evidence_id(row, f"E16.values[{idx}]")
        prop_id = row.get("propertyId")
        require(exact_text(prop_id), "MISSING_IDENTITY", f"E16.values[{idx}].propertyId")
        obj = ensure_object(row.get("objectId"), row.get("classId"), row.get("tag"))
        require(type(row.get("value")) in (int, Decimal, bool) or exact_text(row.get("value")),
                "MISSING_OR_INVALID_VALUE", f"E16.values[{idx}]")
        value_entry = {
            "attributeId": prop_id,
            "value": row.get("value"),
            "status": "approved",
            "decisionId": decision_id,
            "evidenceId": ev_id,
        }
        if "unit" in row:
            value_entry["unit"] = row["unit"]
        obj["values"].append(value_entry)

    relations: list[dict] = []
    for idx, row in enumerate(raw_links):
        require(isinstance(row, dict), "INVALID_RECORD", f"E16.links[{idx}]")
        require(row.get("status") == "agreed", "NOT_APPROVED", f"E16.links[{idx}]")
        decision_id = row.get("decisionId")
        require(exact_text(decision_id), "MISSING_APPROVAL_EVIDENCE", f"E16.links[{idx}]")
        ev_id = evidence_id(row, f"E16.links[{idx}]")
        source_id = row.get("objectId")
        target_id = row.get("targetId")
        rel_type_id = row.get("relationId")
        require(all(exact_text(v) for v in (source_id, target_id, rel_type_id)),
                "MISSING_IDENTITY", f"E16.links[{idx}]")
        ensure_object(source_id, row.get("classId"))
        ensure_object(target_id, row.get("targetClassId"))
        relations.append({
            "relationId": f"REL-{idx + 1:03d}",
            "relationTypeId": rel_type_id,
            "sourceId": source_id,
            "sourceRevision": object_revision,
            "targetId": target_id,
            "targetRevision": object_revision,
            "status": "approved",
            "decisionId": decision_id,
            "evidenceId": ev_id,
        })

    return {
        "format": "handover-rehearsal/1",
        "synthetic": synthetic,
        "flow": "E16",
        "kind": "validated",
        "producer": "Audit",
        "state": "published",
        "projectId": project_id,
        "packageId": package_id,
        "revision": revision,
        "baselineId": baseline_id,
        "inputs": list(inputs) if inputs is not None else [],
        "objects": list(objects.values()),
        "relations": relations,
    }
