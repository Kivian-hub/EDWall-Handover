"""Local SQLite history for accepted synthetic Handover decisions."""

from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .decisions import Decision, ExceptionGrant, HistoryEntry, Scope, record_decision, require_aware


class DecisionConflict(ValueError):
    """The same scoped decision ID already identifies different contents."""


class DecisionStaleRevision(ValueError):
    """The caller's expected generation does not match the current scoped generation."""

    def __init__(self, expected, actual):
        self.expected = expected
        self.actual = actual
        super().__init__(f"Stale generation: expected {expected}, current {actual}")


def utc_text(at):
    require_aware(at)
    return at.astimezone(timezone.utc).isoformat()


def encode(decision):
    payload = {
        "status": decision.status,
        "at": utc_text(decision.at),
        "selected": sorted(decision.selected, key=repr),
        "exception": None,
    }
    if decision.author is not None:
        payload["author"] = decision.author
    grant = decision.exception
    if grant is not None:
        if grant.scope != decision.scope:
            raise ValueError("Exception and decision scopes must match.")
        payload["exception"] = {
            "policy": grant.policy_id, "keys": sorted(grant.keys, key=repr),
            "reason": grant.reason, "author": grant.author,
            "starts": utc_text(grant.starts_at), "expires": utc_text(grant.expires_at),
        }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def decode(body, scope):
    def object_key(value):
        return tuple(value) if isinstance(value, list) else value

    payload = json.loads(body)
    exception = payload["exception"]
    grant = None
    if exception is not None:
        grant = ExceptionGrant(
            scope, exception["policy"],
            frozenset((group, object_key(key)) for group, key in exception["keys"]),
            exception["reason"], exception["author"], datetime.fromisoformat(exception["starts"]),
            datetime.fromisoformat(exception["expires"]),
        )
    return Decision(scope, payload["status"], datetime.fromisoformat(payload["at"]),
                    frozenset(object_key(key) for key in payload["selected"]), grant, payload.get("author"))


class DecisionStore:
    """Append-only decisions plus append-only withdrawals.

    decision_history is never edited.  A withdrawal is a separate immutable record
    and effective_history is a view that excludes the withdrawn decisions.
    """

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA busy_timeout=5000")
            db.execute("""
                CREATE TABLE IF NOT EXISTS decision_history (
                    project TEXT NOT NULL, case_id TEXT NOT NULL, revision TEXT NOT NULL,
                    rule_version TEXT NOT NULL, decision_id TEXT NOT NULL, body TEXT NOT NULL,
                    PRIMARY KEY (project, case_id, revision, rule_version, decision_id)
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS decision_withdrawals (
                    project TEXT NOT NULL, case_id TEXT NOT NULL, revision TEXT NOT NULL,
                    rule_version TEXT NOT NULL, decision_id TEXT NOT NULL,
                    withdrawal_id TEXT NOT NULL, actor TEXT NOT NULL, reason TEXT NOT NULL,
                    at TEXT NOT NULL, decision_sha256 TEXT NOT NULL,
                    PRIMARY KEY (project, case_id, revision, rule_version, decision_id),
                    UNIQUE (project, case_id, revision, rule_version, withdrawal_id)
                )
            """)

    @staticmethod
    def _scope_args(project, scope):
        return (project, scope.case_id, scope.revision, scope.rule_version)

    @staticmethod
    def _generation(db, project, scope):
        args = (project, scope.case_id, scope.revision, scope.rule_version)
        decisions = db.execute("""
            SELECT COUNT(*) FROM decision_history
            WHERE project=? AND case_id=? AND revision=? AND rule_version=?
        """, args).fetchone()[0]
        withdrawals = db.execute("""
            SELECT COUNT(*) FROM decision_withdrawals
            WHERE project=? AND case_id=? AND revision=? AND rule_version=?
        """, args).fetchone()[0]
        return int(decisions) + int(withdrawals)

    def generation(self, project: str, scope: Scope) -> int:
        with closing(sqlite3.connect(self.path)) as db:
            return self._generation(db, project, scope)

    def record(self, project: str, decision_id: str, decision: Decision) -> HistoryEntry:
        entry, _ = self.record_once(project, decision_id, decision)
        return entry

    def record_once(self, project: str, decision_id: str, decision: Decision, *,
                    expected_generation: int | None = None) -> tuple[HistoryEntry, bool]:
        entry, = record_decision((), decision_id, decision)
        scope = decision.scope
        key = (project, scope.case_id, scope.revision, scope.rule_version, decision_id)
        body = encode(decision)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                if expected_generation is not None and expected_generation != self._generation(db, project, scope):
                    raise DecisionStaleRevision(expected_generation, self._generation(db, project, scope))
                insert = db.execute("""
                    INSERT INTO decision_history VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT (project, case_id, revision, rule_version, decision_id) DO NOTHING
                """, (*key, body))
                saved, = db.execute("""
                    SELECT body FROM decision_history
                    WHERE project=? AND case_id=? AND revision=? AND rule_version=? AND decision_id=?
                """, key).fetchone()
                if saved != body:
                    raise DecisionConflict(f"Decision ID already recorded with different contents: {decision_id}")
                db.commit()
            except Exception:
                db.rollback()
                raise
        return entry, insert.rowcount == 1

    def history(self, project: str, scope: Scope) -> tuple[HistoryEntry, ...]:
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""
                SELECT decision_id, body FROM decision_history
                WHERE project=? AND case_id=? AND revision=? AND rule_version=?
                ORDER BY rowid
            """, (project, scope.case_id, scope.revision, scope.rule_version)).fetchall()
        return tuple(HistoryEntry(decision_id, decode(body, scope)) for decision_id, body in rows)

    def effective_history(self, project: str, scope: Scope) -> tuple[HistoryEntry, ...]:
        """Decisions still in force: decision_history minus appended withdrawals."""
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""
                SELECT h.decision_id, h.body FROM decision_history h
                WHERE h.project=? AND h.case_id=? AND h.revision=? AND h.rule_version=?
                  AND NOT EXISTS (
                    SELECT 1 FROM decision_withdrawals w
                    WHERE w.project=h.project AND w.case_id=h.case_id AND w.revision=h.revision
                      AND w.rule_version=h.rule_version AND w.decision_id=h.decision_id)
                ORDER BY h.rowid
            """, (project, scope.case_id, scope.revision, scope.rule_version)).fetchall()
        return tuple(HistoryEntry(decision_id, decode(body, scope)) for decision_id, body in rows)

    def withdraw(self, project: str, scope: Scope, decision_id: str, *, withdrawal_id: str,
                 actor: str, reason: str, at: datetime,
                 expected_generation: int | None = None) -> tuple[dict, bool]:
        """Append a withdrawal record for an existing decision.

        Returns (public_record, created).  A retry with the same withdrawal_id,
        decision, actor and reason is idempotent; any conflicting retry is refused.
        """
        if not (isinstance(withdrawal_id, str) and withdrawal_id.strip()
                and isinstance(actor, str) and actor.strip()
                and isinstance(reason, str) and reason.strip()):
            raise ValueError("withdrawal_id, actor and reason are required")
        require_aware(at)
        key = (project, scope.case_id, scope.revision, scope.rule_version, decision_id)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("""
                    SELECT body FROM decision_history
                    WHERE project=? AND case_id=? AND revision=? AND rule_version=? AND decision_id=?
                """, key).fetchone()
                if row is None:
                    raise KeyError(decision_id)
                existing = db.execute("""
                    SELECT withdrawal_id, actor, reason, decision_sha256
                    FROM decision_withdrawals
                    WHERE project=? AND case_id=? AND revision=? AND rule_version=? AND decision_id=?
                """, key).fetchone()
                if existing is not None:
                    # The server clock can advance between a commit and a lost-response retry.
                    same = existing == (withdrawal_id, actor, reason, sha256(row[0].encode()).hexdigest())
                    if not same:
                        raise DecisionConflict(f"Decision already withdrawn with different record: {decision_id}")
                    db.rollback()
                    return self._withdrawal_public(project, scope, decision_id), False
                if expected_generation is not None and expected_generation != self._generation(db, project, scope):
                    raise DecisionStaleRevision(expected_generation, self._generation(db, project, scope))
                db.execute("""
                    INSERT INTO decision_withdrawals
                    (project, case_id, revision, rule_version, decision_id, withdrawal_id, actor, reason, at, decision_sha256)
                    VALUES (?,?,?,?,?,?,?,?,?,?)
                """, (*key, withdrawal_id, actor, reason, utc_text(at), sha256(row[0].encode()).hexdigest()))
                db.commit()
            except Exception:
                db.rollback()
                raise
        return self._withdrawal_public(project, scope, decision_id), True

    def withdrawals(self, project: str, scope: Scope) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""
                SELECT decision_id, withdrawal_id, actor, reason, at, decision_sha256
                FROM decision_withdrawals
                WHERE project=? AND case_id=? AND revision=? AND rule_version=?
                ORDER BY rowid
            """, (project, scope.case_id, scope.revision, scope.rule_version)).fetchall()
        return [{"decisionId": r[0], "withdrawalId": r[1], "actor": r[2], "reason": r[3],
                 "at": r[4], "decisionSha256": r[5]} for r in rows]

    def withdrawal_for(self, project: str, scope: Scope, decision_id: str):
        return next((w for w in self.withdrawals(project, scope) if w["decisionId"] == decision_id), None)

    def _withdrawal_public(self, project, scope, decision_id):
        with closing(sqlite3.connect(self.path)) as db:
            r = db.execute("""
                SELECT decision_id, withdrawal_id, actor, reason, at, decision_sha256
                FROM decision_withdrawals
                WHERE project=? AND case_id=? AND revision=? AND rule_version=? AND decision_id=?
            """, (*self._scope_args(project, scope), decision_id)).fetchone()
        if r is None:
            return None
        return {"decisionId": r[0], "withdrawalId": r[1], "actor": r[2], "reason": r[3],
                "at": r[4], "decisionSha256": r[5], "generation": self.generation(project, scope)}
