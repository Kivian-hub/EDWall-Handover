"""Evaluate local HO-3 decisions and preserve accepted decisions in history."""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from .readiness import Metric, Position, PositionKey, calculate_readiness


RequirementKey = tuple[str, PositionKey]


@dataclass(frozen=True)
class Assessment:
    position: Position
    object_key: PositionKey
    state: str
    exception_allowed: bool = False

    @property
    def key(self) -> RequirementKey:
        return self.position.group, self.position.key


@dataclass(frozen=True)
class Scope:
    case_id: str
    revision: str
    rule_version: str


def require_aware(at: datetime) -> None:
    if at.utcoffset() is None:
        raise ValueError("Decision times require a time zone.")


@dataclass(frozen=True)
class ExceptionGrant:
    scope: Scope
    policy_id: str
    keys: frozenset[RequirementKey]
    reason: str
    author: str
    starts_at: datetime
    expires_at: datetime

    def __post_init__(self):
        require_aware(self.starts_at)
        require_aware(self.expires_at)
        if self.starts_at >= self.expires_at:
            raise ValueError("An exception must expire after its start.")


@dataclass(frozen=True)
class Decision:
    scope: Scope
    status: str
    at: datetime
    selected: frozenset[PositionKey] = frozenset()
    exception: ExceptionGrant | None = None
    author: str | None = None


@dataclass(frozen=True)
class HistoryEntry:
    decision_id: str
    decision: Decision


@dataclass(frozen=True)
class Evaluation:
    decision: Decision
    metrics: dict[str, Metric] | None
    blockers: frozenset[RequirementKey] = frozenset()
    excluded: frozenset[PositionKey] = frozenset()
    missing_dependencies: frozenset[PositionKey] = frozenset()
    history: tuple[HistoryEntry, ...] = ()
    review_required: tuple[str, ...] = ()

    @property
    def unconditional_full_export(self) -> bool:
        return self.decision.status == "accepted"


def record_decision(history: tuple[HistoryEntry, ...], decision_id: str,
                    decision: Decision) -> tuple[HistoryEntry, ...]:
    """Append an accepted local decision, or return its existing history on replay."""
    if not decision_id.strip() or decision.status not in ("accepted", "partial", "conditional"):
        raise ValueError("An accepted decision and a non-blank decision ID are required.")
    for entry in history:
        if entry.decision_id == decision_id:
            if entry.decision != decision:
                raise ValueError(f"Decision ID already recorded with different contents: {decision_id}")
            return history
    return (*history, HistoryEntry(decision_id, decision))


def evaluate_decision(assessments: Iterable[Assessment], action: str, *, scope: Scope,
                      at: datetime, full_scope_access: bool,
                      selection: Collection[PositionKey] = (),
                      dependencies: Mapping[PositionKey, Collection[PositionKey]] | None = None,
                      grant: ExceptionGrant | None = None,
                      allowed_policy_id: str | None = None,
                      history: tuple[HistoryEntry, ...] = ()) -> Evaluation:
    """Evaluate a complete local case at an explicit instant without editing its history."""
    if full_scope_access is not True:
        return Evaluation(Decision(scope, "access-denied", at), None)
    require_aware(at)
    if action not in ("full", "partial", "conditional"):
        raise ValueError(f"Unknown decision action: {action}")
    if not all(value.strip() for value in (scope.case_id, scope.revision, scope.rule_version)):
        raise ValueError("A decision requires a case, revision and rule version.")

    rows = tuple(assessments)
    for row in rows:
        if row.position.met is not (row.state == "met"):
            raise ValueError(f"Assessment conflicts with readiness state: {row.key}")
    metrics = calculate_readiness((row.position for row in rows), full_scope_access=True)
    blockers = frozenset((group, key) for group, metric in metrics.items()
                         for key in (*metric.missing, *metric.unknown))
    blockers |= frozenset(row.key for row in rows if row.state == "disappeared")
    blocked_rows = [row for row in rows if row.key in blockers]
    object_keys = frozenset(row.object_key for row in rows)

    review_required = tuple(entry.decision_id for entry in history
                            if entry.decision.scope == scope
                            and entry.decision.status == "conditional"
                            and entry.decision.exception is not None
                            and entry.decision.exception.expires_at <= at)
    decision = Decision(scope, "blocked", at)
    excluded = frozenset()
    missing_dependencies = frozenset()
    if action == "full" and object_keys and not blockers and grant is None:
        decision = Decision(scope, "accepted", at, object_keys)
    if action == "partial":
        selected = frozenset(selection)
        required = frozenset(key for owner in selected for key in (dependencies or {}).get(owner, ()))
        missing_dependencies = required - selected
        if selected and selected < object_keys and not missing_dependencies and not any(
            row.object_key in selected for row in blocked_rows
        ):
            decision = Decision(scope, "partial", at, selected)
            excluded = object_keys - selected
    if (action == "conditional" and grant is not None and grant.scope == scope
            and grant.policy_id == allowed_policy_id and grant.policy_id.strip()
            and grant.author.strip() and grant.reason.strip()
            and grant.starts_at <= at < grant.expires_at and blockers and grant.keys == blockers
            and all(row.position.applicability == "required" and row.state == "unmet"
                    and row.exception_allowed is True for row in blocked_rows)):
        decision = Decision(scope, "conditional", at, object_keys, grant)
    return Evaluation(decision, metrics, blockers, excluded, missing_dependencies, history,
                      review_required)
