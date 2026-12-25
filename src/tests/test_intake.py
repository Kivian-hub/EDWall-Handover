import json
from hashlib import sha256
from pathlib import Path

import pytest

from handover.intake import IntakeError, validate_inputs

from test_inputs import ROOT


FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/ho-1-pre"


@pytest.fixture
def inputs():
    return [(FIXTURES / f"{flow}.json").read_bytes() for flow in ("e04", "e16", "e17")]


def revise(inputs, index, change):
    document = json.loads(inputs[index])
    change(document)
    inputs[index] = json.dumps(document).encode("utf-8")


def reject(inputs, code, locator=None):
    with pytest.raises(IntakeError) as error:
        validate_inputs(*inputs)
    assert error.value.code == code
    if locator is not None:
        assert error.value.location == locator


def link_standard(inputs):
    digest = sha256(inputs[0]).hexdigest()
    revise(inputs, 1, lambda audit: audit["inputs"][0].update(sha256=digest))


def test_valid_snapshot_can_be_replayed(inputs):
    refs = validate_inputs(*inputs)
    assert [(ref.flow, ref.package_id, ref.revision) for ref in refs] == [
        ("E04", "requirements", "STD-01"),
        ("E16", "approved-set", "AU-02"),
        ("E17", "confirmed-model", "3D-03"),
    ]
    assert [ref.sha256 for ref in refs] == [sha256(raw).hexdigest() for raw in inputs]
    assert validate_inputs(*inputs) == refs


def test_reject_archival_delivery(inputs):
    inputs[1] = (ROOT / "contracts/wire/delivery-R2/manifest.json").read_bytes()
    reject(inputs, "DELIVERY_BELONGS_TO_AUDIT", "E16")


@pytest.mark.parametrize("status", ["disputed", "checked", "corrected", "unknown", None])
def test_reject_value_without_approval(inputs, status):
    revise(inputs, 1, lambda audit: audit["objects"][0]["values"][0].update(status=status))
    reject(inputs, "NOT_APPROVED", (("EQ-007", "R02"), ("power",)))


def test_reject_verified_projection_even_with_approved_rows(inputs):
    revise(inputs, 1, lambda audit: audit.update(flow="E12"))
    reject(inputs, "WRONG_FLOW", "E16")


def test_reject_missing_required_model(inputs):
    reject(inputs[:2], "REQUIRED_MODEL_MISSING", "E17")


def test_model_absence_requires_documented_non_applicability(inputs):
    revise(inputs, 0, lambda standard: standard["classes"][0].update(model="not-applicable"))
    link_standard(inputs)
    reject(inputs[:2], "UNKNOWN_MODEL_APPLICABILITY", ("EQ-007", "R02"))
    revise(inputs, 0, lambda standard: standard["classes"][0].update(modelReason="No 3D scope."))
    link_standard(inputs)
    assert [ref.flow for ref in validate_inputs(*inputs[:2])] == ["E04", "E16"]


def test_reject_unknown_model_applicability_with_model(inputs):
    revise(inputs, 0, lambda standard: standard["classes"][0].update(model="unknown"))
    link_standard(inputs)
    reject(inputs, "UNKNOWN_MODEL_APPLICABILITY", ("EQ-007", "R02"))


def test_reject_changed_input_bytes_and_recover(inputs):
    original = inputs[1]
    inputs[1] += b" "
    reject(inputs, "INPUT_MISMATCH", "E17")
    inputs[1] = original
    assert validate_inputs(*inputs)[1].revision == "AU-02"


def test_reject_wrong_project(inputs):
    revise(inputs, 2, lambda model: model.update(projectId="HO-SYN-02"))
    reject(inputs, "PROJECT_MISMATCH", "E17")


def test_reject_wrong_object_revision(inputs):
    revise(inputs, 2, lambda model: model["bindings"][0].update(objectRevision="R2"))
    reject(inputs, "UNEXPECTED_MODEL_OBJECT", ("EQ-007", "R2", "mesh-007"))


@pytest.mark.parametrize("bindings,code", [
    ([], "MODEL_COVERAGE_GAP"),
    ([{"objectId": "EQ-007", "objectRevision": "R02", "elementId": "mesh-007",
       "status": "disputed", "evidenceId": "MODEL-EV-07"}], "UNCONFIRMED_BINDING"),
])
def test_reject_missing_or_unconfirmed_binding(inputs, bindings, code):
    revise(inputs, 2, lambda model: model.update(bindings=bindings))
    reject(inputs, code)


def test_reject_approved_value_without_evidence(inputs):
    revise(inputs, 1, lambda audit: audit["objects"][0]["values"][0].pop("evidenceId"))
    reject(inputs, "MISSING_APPROVAL_EVIDENCE", (("EQ-007", "R02"), ("power",)))


def test_reject_unapproved_relation(inputs):
    revise(inputs, 1, lambda audit: audit["relations"][0].update(status="corrected"))
    reject(inputs, "NOT_APPROVED", ("REL-01",))


def test_reject_relation_to_stale_revision(inputs):
    revise(inputs, 1, lambda audit: audit["relations"][0].update(targetRevision="R00"))
    reject(inputs, "UNKNOWN_OBJECT_REVISION", (("REL-01",), "target"))


def test_zero_is_an_approved_value(inputs):
    revise(inputs, 1, lambda audit: audit["objects"][0]["values"][0].update(value=0))
    digest = sha256(inputs[1]).hexdigest()
    revise(inputs, 2, lambda model: model["inputs"][1].update(sha256=digest))
    assert validate_inputs(*inputs)[1].sha256 == digest


def test_reject_production_marker(inputs):
    revise(inputs, 1, lambda audit: audit.update(synthetic=False))
    reject(inputs, "UNSUPPORTED_FORMAT", "E16")


def test_reject_ambiguous_json(inputs):
    inputs[1] = inputs[1].replace(b'"flow": "E16"', b'"flow": "E12", "flow": "E16"')
    reject(inputs, "DUPLICATE_MEMBER", "flow")
