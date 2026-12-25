"""Materialize the permitted fields of a checked synthetic snapshot."""

from collections import defaultdict

from .intake import checked_snapshot, reference_data


def identity(row):
    return row["objectId"], row["objectRevision"]


def materialize_register(standard_raw, audit_raw, model_raw=None):
    refs, audit, model, model_applicability = checked_snapshot(standard_raw, audit_raw, model_raw)
    objects = {identity(row): row for row in audit["objects"]}
    relations = defaultdict(list)
    bindings = defaultdict(list)

    for row in audit["relations"]:
        source = row["sourceId"], row["sourceRevision"]
        target = row["targetId"], row["targetRevision"]
        for owner, related, direction in ((source, target, "outgoing"),
                                          (target, source, "incoming")):
            relations[owner].append({
                "tag": objects[related]["tag"],
                "objectId": related[0],
                "objectRevision": related[1],
                "relationId": row["relationId"],
                "relationTypeId": row["relationTypeId"],
                "direction": direction,
                "decisionId": row["decisionId"],
                "evidenceId": row["evidenceId"],
            })

    if model is not None:
        for row in model["bindings"]:
            bindings[identity(row)].append({
                "elementId": row["elementId"],
                "modelRevision": model["modelRevision"],
                "evidenceId": row["evidenceId"],
            })

    entries = []
    for key, row in objects.items():
        properties = []
        for value in row["values"]:
            raw = value["value"]
            properties.append({
                "attributeId": value["attributeId"],
                "value": str(raw).lower() if type(raw) is bool else str(raw),
                "unit": value.get("unit") if isinstance(value.get("unit"), str) else "",
                "decisionId": value["decisionId"],
                "evidenceId": value["evidenceId"],
            })
        entries.append({
            "objectId": key[0],
            "objectRevision": key[1],
            "tag": row["tag"],
            "classId": row["classId"],
            "properties": properties,
            "relations": relations[key],
            "bindings": bindings[key],
            "modelApplicability": model_applicability[key],
        })

    entries.sort(key=lambda row: (row["classId"], row["tag"], identity(row)))
    return {
        "synthetic": True,
        "projectId": refs[0].project_id,
        "revision": refs[1].revision,
        "sources": [reference_data(ref) for ref in refs],
        "entries": entries,
    }
