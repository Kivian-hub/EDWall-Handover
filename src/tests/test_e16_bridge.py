"""Tests for Contracts E16 validated -> handover-rehearsal/1 E16 bridge."""

import json
from hashlib import sha256
from pathlib import Path

import pytest

from handover.intake import IntakeError, from_contracts_validated_e16, validate_inputs

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/ho-1-pre"


def _contracts_e16():
    return {
        "values": [
            {
                "objectId": "EQ-007",
                "classId": "motor",
                "propertyId": "power",
                "raw": "90",
                "value": "90",
                "unit": "kW",
                "status": "agreed",
                "decisionId": "D-007",
                "evidence": {"locator": "R1/equipment.csv#B2"},
            }
        ],
        "links": [
            {
                "objectId": "EQ-007",
                "classId": "motor",
                "relationId": "described-by",
                "targetId": "DOC-014",
                "targetClassId": "load-sheet",
                "status": "agreed",
                "decisionId": "D-008",
                "evidence": {"locator": "R1/links.csv#A2"},
            }
        ],
    }


def test_converts_contracts_e16_to_handover_rehearsal():
    converted = from_contracts_validated_e16(
        _contracts_e16(),
        project_id="HO-SYN-01",
        revision="AU-03",
        baseline_id="BL-01",
        object_revision="R02",
    )
    assert converted["format"] == "handover-rehearsal/1"
    assert converted["flow"] == "E16"
    assert converted["kind"] == "validated"
    assert converted["producer"] == "Audit"
    assert converted["baselineId"] == "BL-01"
    assert len(converted["objects"]) == 2
    eq = next(o for o in converted["objects"] if o["objectId"] == "EQ-007")
    assert eq["values"] == [{
        "attributeId": "power",
        "value": "90",
        "unit": "kW",
        "status": "approved",
        "decisionId": "D-007",
        "evidenceId": "R1/equipment.csv#B2",
    }]
    assert converted["relations"] == [{
        "relationId": "REL-001",
        "relationTypeId": "described-by",
        "sourceId": "EQ-007",
        "sourceRevision": "R02",
        "targetId": "DOC-014",
        "targetRevision": "R02",
        "status": "approved",
        "decisionId": "D-008",
        "evidenceId": "R1/links.csv#A2",
    }]


def test_converted_e16_passes_validate_inputs():
    standard_raw = (FIXTURES / "e04.json").read_bytes()
    standard_ref = {
        "flow": "E04",
        "projectId": "HO-SYN-01",
        "packageId": "requirements",
        "revision": "STD-01",
        "sha256": sha256(standard_raw).hexdigest(),
    }
    standard = json.loads(standard_raw)
    standard["classes"][0]["model"] = "not-applicable"
    standard["classes"][0]["modelReason"] = "Bridge test without 3D."
    standard_raw = json.dumps(standard).encode("utf-8")
    standard_ref["sha256"] = sha256(standard_raw).hexdigest()

    converted = from_contracts_validated_e16(
        _contracts_e16(),
        project_id="HO-SYN-01",
        revision="AU-03",
        baseline_id="BL-01",
        object_revision="R02",
        inputs=[standard_ref],
    )
    audit_raw = json.dumps(converted).encode("utf-8")
    refs = validate_inputs(standard_raw, audit_raw)
    assert [r.flow for r in refs] == ["E04", "E16"]


def test_rejects_non_agreed_and_missing_evidence_locator():
    bad_status = _contracts_e16()
    bad_status["values"][0]["status"] = "checked"
    with pytest.raises(IntakeError) as exc:
        from_contracts_validated_e16(bad_status, project_id="P1", revision="R1", baseline_id="B1")
    assert exc.value.code == "NOT_APPROVED"

    bad_ev = _contracts_e16()
    bad_ev["links"][0]["evidence"] = {"locator": ""}
    with pytest.raises(IntakeError) as exc:
        from_contracts_validated_e16(bad_ev, project_id="P1", revision="R1", baseline_id="B1")
    assert exc.value.code == "MISSING_APPROVAL_EVIDENCE"


@pytest.mark.parametrize("blank", ["", " \t ", None])
def test_rejects_empty_approved_values(blank):
    payload = _contracts_e16()
    payload["values"][0]["value"] = blank
    with pytest.raises(IntakeError) as error:
        from_contracts_validated_e16(payload, project_id="HO-SYN-01", revision="R1", baseline_id="BL")
    assert error.value.code == "MISSING_OR_INVALID_VALUE"


@pytest.mark.parametrize("first_class", ["motor", "unknown"])
def test_rejects_conflicting_class_on_link(first_class):
    payload = _contracts_e16()
    payload["values"][0]["classId"] = first_class
    payload["links"][0]["classId"] = "pump"
    with pytest.raises(IntakeError) as error:
        from_contracts_validated_e16(payload, project_id="HO-SYN-01", revision="R1", baseline_id="BL")
    assert error.value.code == "OBJECT_CLASS_CONFLICT"
