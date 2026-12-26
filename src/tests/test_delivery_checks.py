"""Independent E20 checks against an approved synthetic E16 and a pinned register."""

from copy import deepcopy
from pathlib import Path
import json
from zipfile import ZipFile

import pytest

from handover.delivery_checks import matches_publications, matches_register
from handover.register import materialize_register


@pytest.fixture
def complete():
    with ZipFile(Path(__file__).resolve().parents[2] / "fixtures/registered-e20.zip") as sample:
        entries = materialize_register(*(sample.read(f"fixtures/{name}.json")
                                         for name in ("e04", "e16", "e17")))["entries"]
        audit, model = (json.loads(sample.read(f"http/{flow}/data/payload.json")) for flow in ("E16", "E17"))
    assert matches_register(list(reversed(entries)), entries)
    assert matches_publications(entries, audit, model)
    assert audit["values"][0]["value"] == "90"
    return entries, audit, model


@pytest.mark.parametrize("field,value", [
    ("value", "110"), ("value", 90), ("unit", "MW"), ("decisionId", "another"),
    ("evidenceId", "other"), ("attributeId", "Power"),
])
def test_different_property_is_never_issued(complete, field, value):
    entries, _, _ = complete
    changed = deepcopy(entries)
    next(e for e in changed if e["objectId"] == "EQ-007")["properties"][0][field] = value
    assert not matches_register(changed, entries)


@pytest.mark.parametrize("field", ["objectRevision", "objectId", "tag", "classId"])
def test_register_identity_is_exact(complete, field):
    entries, _, _ = complete
    changed = deepcopy(entries)
    changed[0][field] += "0"
    assert not matches_register(changed, entries)


@pytest.mark.parametrize("collection", ["properties", "bindings", "relations"])
def test_duplicates_and_omissions_are_not_a_selection(complete, collection):
    entries, _, _ = complete
    changed = deepcopy(entries)
    rows = next(e[collection] for e in changed if e[collection])
    rows.append(rows[0])
    assert not matches_register(changed, entries)
    rows.clear()
    assert not matches_register(changed, entries)
    assert not matches_register(entries[:-1], entries)
    assert not matches_register([entries[0], entries[0]], entries)


def test_altered_projection_cannot_override_agreed_wire_values(complete):
    entries, audit, model = complete
    motor = next(e for e in entries if e["objectId"] == "EQ-007")
    motor["properties"][0]["value"] = "110"
    assert not matches_publications(entries, audit, model)
    motor["properties"][0]["value"] = "90"
    motor["bindings"][0]["elementId"] = "mesh-008"
    assert not matches_publications(entries, audit, model)
