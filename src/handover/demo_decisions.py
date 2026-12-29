"""Attach persisted synthetic decision evidence to the exact Portable snapshot."""

from datetime import datetime, timedelta

from .decision_store import DecisionStore, utc_text
from .decisions import Assessment, ExceptionGrant, Scope, evaluate_decision
from .readiness import Position, model_link_positions
from .register import identity


def attach_demo_decisions(snapshot: dict, store: DecisionStore) -> dict:
    project = snapshot["projectId"]
    revision = snapshot["revision"]
    scope = Scope("HO-DEMO-PASSPORTS", revision, snapshot["sources"][0]["revision"])
    at = datetime.fromisoformat(snapshot["effectiveOn"] + "T12:00:00+00:00")
    reviewed_at = datetime.fromisoformat("2026-02-02T12:00:00+00:00")
    rows = [Assessment(position, position.key, "met" if position.met else "unknown")
            for position in model_link_positions(snapshot)]
    grant = None
    if revision == "AU-02":
        equipment = next(row for row in rows if row.position.met)
        issue = Assessment(Position("DEMO-ISSUE-01", "criticalIssues", "required", False),
                           equipment.object_key, "unmet", True)
        rows.append(issue)
        grant = ExceptionGrant(scope, "DEMO-POLICY", frozenset({issue.key}),
                               "Temporary deviation approved for the January pilot.",
                               "DEMO-REVIEWER", at, at + timedelta(days=14))

    action = "conditional" if grant else "full"
    options = dict(scope=scope, full_scope_access=True, grant=grant, allowed_policy_id="DEMO-POLICY")
    original = evaluate_decision(rows, action, at=at, **options)
    store.record(project, "DEMO-DECISION-01", original.decision)
    history = store.history(project, scope)
    review = evaluate_decision(rows, action, at=reviewed_at, history=history, **options)
    decisions = []
    for entry in history:
        decision = entry.decision
        exception = decision.exception
        decisions.append({
            "decisionId": entry.decision_id,
            "status": decision.status,
            "at": utc_text(decision.at),
            "selected": sorted(decision.selected, key=repr),
            "reviewRequired": entry.decision_id in review.review_required,
            "exception": {
                "policy": exception.policy_id, "reason": exception.reason,
                "author": exception.author, "expires": utc_text(exception.expires_at),
            } if exception else None,
        })
    # The exception permits a conditional decision, not closure of the finding.
    # Attach only to its actual object, never to every object in the decision.
    entries = snapshot["entries"]
    if grant:
        finding = {"met": issue.position.met, "applicability": issue.position.applicability,
                   "reason": grant.reason, "author": grant.author, "expires": utc_text(grant.expires_at),
                   "reviewRequired": "DEMO-DECISION-01" in review.review_required}
        entries = [{**item, "criticalIssues": [*item.get("criticalIssues", ()), finding]}
                   if identity(item) == issue.object_key else item for item in entries]
    return {**snapshot, "entries": entries, "decisions": decisions, "decisionReviewAt": utc_text(reviewed_at)}
