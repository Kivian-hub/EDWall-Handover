from fractions import Fraction

import pytest

from handover.build_prototype import demo_snapshots
from handover.readiness import Position, calculate_readiness, model_link_positions


def test_model_metric_reuses_checked_register_and_retains_exclusion():
    current, _ = demo_snapshots()
    metric = calculate_readiness(model_link_positions(current), full_scope_access=True)["modelLinks"]
    assert (metric.numerator, metric.denominator, metric.share) == (1, 1, Fraction(1))
    excluded, = metric.excluded
    assert excluded.key == ("DOC-014", "R01")
    assert excluded.reason == "Document reference has no geometry."


def test_scope_denial_does_not_read_positions():
    def inaccessible_positions():
        pytest.fail("positions were read without full access")
        yield

    with pytest.raises(PermissionError):
        calculate_readiness(inaccessible_positions(), full_scope_access=False)


def test_duplicate_required_position_cannot_inflate_completeness():
    position = Position("DOC-014", "documents", "required", True)
    with pytest.raises(ValueError, match="Duplicate position"):
        calculate_readiness([position, position], full_scope_access=True)
