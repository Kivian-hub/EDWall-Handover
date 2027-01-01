"""WSGI entry point for the local Server rehearsal of one configured HO-3 case."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from http import HTTPStatus
import json

from .decision_store import DecisionConflict, DecisionStaleRevision, DecisionStore, encode
from .decisions import Assessment, ExceptionGrant, Scope, evaluate_decision


@dataclass(frozen=True)
class Case:
    project: str
    scope: Scope
    assessments: tuple[Assessment, ...]
    proposal: ExceptionGrant | None
    allowed_policy_id: str

    @property
    def path(self) -> str:
        scope = self.scope
        return f"/projects/{self.project}/cases/{scope.case_id}/{scope.revision}/{scope.rule_version}/decisions"


def response(start_response, status, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    start_response(f"{status.value} {status.phrase}", [
        ("Content-Type", "application/json; charset=utf-8"),
        ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
    ])
    return [body]


def read_submission(environ):
    size = int(environ.get("CONTENT_LENGTH", "0") or "0")
    if not 0 < size <= 4096:
        raise ValueError("Invalid submission length.")
    raw = environ["wsgi.input"].read(size)
    if len(raw) != size:
        raise ValueError("Incomplete submission.")
    body = json.loads(raw)
    if (not isinstance(body, dict) or not {"decisionId", "action"} <= set(body)
            or not set(body) <= {"decisionId", "action", "expectedGeneration"}):
        raise ValueError("Only decisionId, action and optional expectedGeneration can be submitted.")
    decision_id = body["decisionId"]
    if not isinstance(decision_id, str) or not decision_id.strip() or len(decision_id) > 128:
        raise ValueError("Invalid decision ID.")
    if body["action"] not in ("full", "conditional"):
        raise ValueError("Unsupported action.")
    expected = body.get("expectedGeneration")
    if expected is not None and (type(expected) is not int or expected < 0):
        raise ValueError("Invalid expectedGeneration.")
    return decision_id, body["action"], expected


class DecisionServer:
    """Use REMOTE_USER from the trusted WSGI host and an ACL for the configured case."""

    def __init__(self, store: DecisionStore, case: Case, permissions: Mapping[str, frozenset[str]],
                 clock: Callable[[], datetime], *, resolve_permissions=None):
        self.store = store
        self.case = case
        self.permissions = permissions
        self.clock = clock
        self.resolve_permissions = resolve_permissions

    def permissions_for(self, user):
        if self.resolve_permissions is not None:
            return self.resolve_permissions(user)
        return self.permissions.get(user, frozenset())

    def allowed_actions(self, user):
        permissions = self.permissions_for(user)
        if not {"read", "decide"} <= permissions:
            return ()
        if (self.case.proposal is not None and "approve-exception" in permissions
                and user != self.case.proposal.author):
            return ("full", "conditional")
        return ("full",)

    def __call__(self, environ, start_response):
        user = environ.get("REMOTE_USER")
        method = environ.get("REQUEST_METHOD")
        reply = lambda status, body: response(start_response, status, body)
        if not user:
            return reply(HTTPStatus.UNAUTHORIZED, {"error": "authentication-required"})
        if environ.get("PATH_INFO") != self.case.path:
            return reply(HTTPStatus.NOT_FOUND, {"error": "not-found"})
        if method not in ("GET", "POST"):
            return reply(HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method-not-allowed"})
        permissions = self.permissions_for(user)
        if "read" not in permissions:
            return reply(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        if method == "GET":
            history = self.store.history(self.case.project, self.case.scope)
            withdrawals = self.store.withdrawals(self.case.project, self.case.scope)
            by_id = {item["decisionId"]: item for item in withdrawals}
            entries = []
            for entry in history:
                item = {"decisionId": entry.decision_id, **json.loads(encode(entry.decision))}
                if entry.decision_id in by_id:
                    item["withdrawn"] = by_id[entry.decision_id]
                entries.append(item)
            active = self.store.effective_history(self.case.project, self.case.scope)
            result = self.evaluate("full", self.clock(), user, active)
            return reply(HTTPStatus.OK, {
                "revision": self.case.scope.revision,
                "generation": len(history) + len(withdrawals),
                "history": entries,
                "withdrawals": withdrawals,
                "reviewRequired": result.review_required,
            })
        if "decide" not in permissions:
            return reply(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        try:
            decision_id, action, expected = read_submission(environ)
        except ValueError:
            return reply(HTTPStatus.BAD_REQUEST, {"error": "invalid-submission"})
        if action not in self.allowed_actions(user):
            return reply(HTTPStatus.FORBIDDEN, {"error": "exception-approval-forbidden"})
        return self.submit(user, decision_id, action, reply, expected_generation=expected)

    def evaluate(self, action, at, user, history=()):
        grant = self.case.proposal if action == "conditional" else None
        return evaluate_decision(
            self.case.assessments, action, scope=self.case.scope, at=at, full_scope_access=True,
            grant=grant, allowed_policy_id=self.case.allowed_policy_id, history=history,
        )

    def submit(self, user, decision_id, action, reply, *, expected_generation=None):
        if action not in self.allowed_actions(user):
            return reply(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        case = self.case
        existing = self.find_decision(decision_id)
        if existing is not None:
            withdrawal = self.store.withdrawal_for(case.project, case.scope, decision_id)
            if withdrawal is not None:
                return reply(HTTPStatus.CONFLICT, {"error": "decision-withdrawn",
                                                   "decisionId": decision_id,
                                                   "withdrawalId": withdrawal["withdrawalId"]})
            return self.replay(existing, user, action, reply)
        decision = replace(self.evaluate(action, self.clock(), user).decision, author=user)
        if decision.status == "blocked":
            return reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "decision-blocked"})
        try:
            entry, created = self.store.record_once(case.project, decision_id, decision,
                                                      expected_generation=expected_generation)
        except DecisionStaleRevision as error:
            return reply(HTTPStatus.CONFLICT, {"error": "STALE_REVISION", "expectedGeneration": error.expected,
                                                "currentGeneration": error.actual})
        except DecisionConflict:
            return self.replay(self.find_decision(decision_id), user, action, reply)
        return reply(HTTPStatus.CREATED if created else HTTPStatus.OK, {
            "decisionId": decision_id, "replayed": not created,
            "generation": self.store.generation(case.project, case.scope),
            **json.loads(encode(entry.decision)),
        })

    def find_decision(self, decision_id):
        history = self.store.history(self.case.project, self.case.scope)
        return next((entry for entry in history if entry.decision_id == decision_id), None)

    def replay(self, existing, user, action, reply):
        if existing is None:
            return reply(HTTPStatus.CONFLICT, {"error": "decision-id-conflict"})
        decision = replace(self.evaluate(action, existing.decision.at, user).decision, author=user)
        if decision != existing.decision:
            return reply(HTTPStatus.CONFLICT, {"error": "decision-id-conflict"})
        return reply(HTTPStatus.OK, {
            "decisionId": existing.decision_id, "replayed": True,
            "generation": self.store.generation(self.case.project, self.case.scope),
            **json.loads(encode(existing.decision)),
        })
