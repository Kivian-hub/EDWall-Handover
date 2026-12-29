from dataclasses import replace

import pytest

from handover.build_prototype import demo_snapshots
from handover.decision_store import DecisionStore
from handover.decisions import Scope
from handover.demo_decisions import attach_demo_decisions


def test_persisted_history_is_replayable_and_revision_scoped(tmp_path):
    path = tmp_path / "history.sqlite"
    current, past = demo_snapshots()
    store = DecisionStore(path)
    current_view = attach_demo_decisions(current, store)
    past_view = attach_demo_decisions(past, store)
    assert current_view["decisions"][0]["status"] == "accepted"
    assert current_view["decisions"][0]["exception"] is None
    assert past_view["decisions"][0]["exception"]["reason"] == (
        "Temporary deviation approved for the January pilot."
    )
    assert past_view["decisions"][0]["reviewRequired"] is True
    assert not any("criticalIssues" in row for view in (current, current_view, past) for row in view["entries"])
    affected, = [row for row in past_view["entries"] if row.get("criticalIssues")]
    assert (affected["objectId"], affected["objectRevision"]) == ("EQ-007", "R02")
    finding, = affected["criticalIssues"]
    assert finding["reviewRequired"] and not finding["met"] and finding["applicability"] == "required"
    assert finding["expires"] == past_view["decisions"][0]["exception"]["expires"]

    reopened = DecisionStore(path)
    assert attach_demo_decisions(current, reopened) == current_view
    assert attach_demo_decisions(past, reopened) == past_view
    scope = Scope("HO-DEMO-PASSPORTS", past["revision"], past["sources"][0]["revision"])
    entry, = reopened.history(past["projectId"], scope)
    assert entry.decision.selected == {("EQ-007", "R02"), ("DOC-014", "R01")}
    assert reopened.history("ANOTHER-PROJECT", scope) == ()
    assert reopened.history(past["projectId"], replace(scope, rule_version="ANOTHER-RULE")) == ()
    modified = replace(entry.decision, exception=replace(entry.decision.exception, reason="Changed"))
    with pytest.raises(ValueError, match="different contents"):
        reopened.record(past["projectId"], entry.decision_id, modified)
    assert reopened.history(past["projectId"], scope) == (entry,)
