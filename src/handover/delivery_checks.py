"""Reconcile the full synthetic E20 scope with the register and original wire facts."""

from collections import Counter
import json


def matches_register(items, entries):
    """Compare exact typed rows, allowing the operator to change their display order."""
    def rows(values):
        return Counter(json.dumps(item, sort_keys=True, separators=(",", ":"), allow_nan=False)
                       for item in values)

    return bool(entries) and rows(items) == rows(entries)


def matches_publications(entries, audit, model):
    """Check fields represented by both wire publications and the pinned projections.

    E16 wire values use text. Handover adds object revisions and local evidence IDs.
    Those fields are bound by the assessed projections, never inferred from a tag.
    """
    values, links, bindings = [], [], []
    for entry in entries:
        source = entry["objectId"], entry["classId"]
        for prop in entry["properties"]:
            values.append((*source, prop["attributeId"], prop["value"], prop["unit"], prop["decisionId"]))
        for link in entry["relations"]:
            if link["direction"] == "outgoing":
                links.append((*source, link["objectId"], link["decisionId"],
                              link["relationId"], link["relationTypeId"]))
        for binding in entry["bindings"]:
            bindings.append((entry["objectId"], binding["elementId"], binding["modelRevision"]))

    if not all(row["status"] == "agreed" for row in audit["values"] + audit["links"]):
        return False
    approved = [(row["objectId"], row["classId"], row["propertyId"], row["value"],
                 row["unit"] if row["unit"] is not None else "", row["decisionId"])
                for row in audit["values"]]
    if Counter(approved) != Counter(values):
        return False

    # Native projections retain the wire relation ID. The E16 bridge uses it
    # as a relation type and generates local relation IDs for the entire set.
    agreed = Counter((row["objectId"], row["classId"], row["targetId"], row["decisionId"], row["relationId"])
                     for row in audit["links"])
    if not any(agreed == Counter((*row[:4], row[index]) for row in links) for index in (4, 5)):
        return False

    confirmed = [(row["objectId"], row["elementId"], model["modelRevision"]) for row in model["objects"]]
    return (all(row.get("status", "confirmed") == "confirmed" for row in model["objects"])
            and Counter(bindings) == Counter(confirmed))
