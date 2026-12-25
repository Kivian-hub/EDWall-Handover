from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from handover.decisions import Assessment, ExceptionGrant, Scope, evaluate_decision, record_decision
from handover.readiness import Position


def test_exception_cannot_transfer_to_another_revision():
    at = datetime(2026, 12, 24, 12, tzinfo=timezone.utc)
    scope = Scope("P-103", "R2", "STD-01")
    row = Assessment(Position("A-01", "criticalIssues", "required", False), "P-103", "unmet", True)
    grant = ExceptionGrant(scope, "P1", frozenset({row.key}), "Temporary approval", "QA",
                           at - timedelta(hours=1), at + timedelta(hours=1))
    result = evaluate_decision([row], "conditional", scope=replace(scope, revision="R3"), at=at,
                               full_scope_access=True, grant=grant, allowed_policy_id="P1")
    assert result.decision.status == "blocked"


def test_disappearance_cannot_be_hidden_as_not_applicable():
    row = Assessment(Position("A-01", "criticalIssues", "not-applicable", False, "N/A"),
                     "P-103", "disappeared", True)
    result = evaluate_decision([row], "full", scope=Scope("P-103", "R2", "STD-01"),
                               at=datetime(2026, 12, 24, 12, tzinfo=timezone.utc), full_scope_access=True)
    assert result.decision.status == "blocked"
    assert result.blockers == frozenset({row.key})


def test_decision_id_replay_rejects_changed_contents():
    scope = Scope("P-103", "R2", "STD-01")
    row = Assessment(Position("A-01", "attributes", "required", True), "P-103", "met")
    at = datetime(2026, 12, 24, 12, tzinfo=timezone.utc)
    result = evaluate_decision([row], "full", scope=scope, at=at, full_scope_access=True)
    history = record_decision((), "D-01", result.decision)
    assert record_decision(history, "D-01", result.decision) is history
    with pytest.raises(ValueError, match="different contents"):
        record_decision(history, "D-01", replace(result.decision, at=at + timedelta(seconds=1)))
