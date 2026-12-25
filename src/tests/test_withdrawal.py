"""Tests for append-only decision withdrawal, generation and expectedGeneration guards."""

from dataclasses import replace
from datetime import datetime, timezone
from io import BytesIO
import json
from pathlib import Path

import pytest

from handover.collaboration import CollabApplication, CollabWorkspace
from handover.decision_server import DecisionServer
from handover.decision_store import DecisionConflict, DecisionStaleRevision, DecisionStore
from handover.decisions import Decision, Scope
from handover.register import materialize_register
from handover.server_local import PERMISSIONS, build_case


ROOT = Path(__file__).resolve().parents[2]
AT = datetime.fromisoformat("2026-12-24T11:59:59+00:00")


def _server(tmp_path):
    snapshot = materialize_register(*[(ROOT / "fixtures/ho-1-pre" / n).read_bytes()
                                       for n in ("e04.json", "e16.json", "e17.json")])
    case = build_case(snapshot)
    store = DecisionStore(tmp_path / "decisions.sqlite")
    server = DecisionServer(store, case, PERMISSIONS, lambda: AT)
    return server, store, case


def _call(app, method, path, body=None, user="reviewer", content_type="application/json"):
    raw = b"" if body is None else json.dumps(body).encode()
    env = {"REQUEST_METHOD": method, "PATH_INFO": path, "REMOTE_USER": user,
           "CONTENT_LENGTH": str(len(raw)), "CONTENT_TYPE": content_type, "wsgi.input": BytesIO(raw)}
    seen = {}
    def start_response(status, headers):
        seen["status"] = int(status.split()[0]); seen["headers"] = headers
    output = b"".join(app(env, start_response))
    try:
        return seen["status"], json.loads(output)
    except json.JSONDecodeError:
        return seen["status"], output.decode("utf-8", "replace")


def test_withdrawal_is_append_only_effective_and_idempotent(tmp_path):
    scope = Scope("C1", "R1", "V1")
    store = DecisionStore(tmp_path / "d.sqlite")
    decision = Decision(scope, "accepted", AT, frozenset({("obj", "R1")}), author="alice")
    entry, created = store.record_once("P", "D-1", decision)
    assert created and store.generation("P", scope) == 1
    assert store.effective_history("P", scope) == (entry,)

    rec, made = store.withdraw("P", scope, "D-1", withdrawal_id="W-1", actor="bob",
                               reason="mistaken entry", at=AT)
    assert made is True and rec["withdrawalId"] == "W-1" and rec["generation"] == 2
    assert store.history("P", scope) == (entry,)  # original bytes remain
    assert store.effective_history("P", scope) == ()  # but it is no longer in force
    assert len(store.withdrawals("P", scope)) == 1
    assert store.withdrawal_for("P", scope, "D-1")["reason"] == "mistaken entry"

    again, made_again = store.withdraw("P", scope, "D-1", withdrawal_id="W-1", actor="bob",
                                       reason="mistaken entry", at=AT)
    assert made_again is False and again["decisionSha256"] == rec["decisionSha256"]
    with pytest.raises(DecisionConflict):
        store.withdraw("P", scope, "D-1", withdrawal_id="W-2", actor="bob", reason="other", at=AT)
    assert store.generation("P", scope) == 2
    with pytest.raises(KeyError):
        store.withdraw("P", scope, "ABSENT", withdrawal_id="W-X", actor="bob", reason="x", at=AT)
    with pytest.raises(ValueError):
        store.withdraw("P", scope, "D-1", withdrawal_id="W-Z", actor="bob", reason="", at=AT)


def test_expected_generation_is_atomic_stale_revision_rejected(tmp_path):
    scope = Scope("C2", "R1", "V1")
    store = DecisionStore(tmp_path / "g.sqlite")
    d1 = Decision(scope, "accepted", AT, frozenset({("obj", "R1")}), author="a")
    d2 = Decision(scope, "accepted", AT, frozenset({("obj", "R1")}), author="b")
    entry, created = store.record_once("P", "D-1", d1, expected_generation=0)
    assert created
    with pytest.raises(DecisionStaleRevision) as error:
        store.record_once("P", "D-2", d2, expected_generation=0)
    assert error.value.actual == 1
    entry2, created2 = store.record_once("P", "D-2", d2, expected_generation=1)
    assert created2 and store.generation("P", scope) == 2
    with pytest.raises(DecisionStaleRevision):
        store.withdraw("P", scope, "D-1", withdrawal_id="W-1", actor="bob", reason="x", at=AT,
                       expected_generation=1)
    rec, made = store.withdraw("P", scope, "D-1", withdrawal_id="W-1", actor="bob", reason="x", at=AT,
                               expected_generation=2)
    assert made and rec["generation"] == 3


def test_decision_server_withdrawal_marks_history_and_refuses_retry(tmp_path):
    server, store, case = _server(tmp_path)
    body = {"decisionId": "D-ACC-1", "action": "conditional", "expectedGeneration": 0}
    status, created = _call(server, "POST", case.path, body)
    assert status == 201 and created["generation"] == 1

    # Second writer with stale generation must not silently overwrite/append.
    stale = _call(server, "POST", case.path, {"decisionId": "D-ACC-2", "action": "conditional",
                                               "expectedGeneration": 0})
    assert stale[0] == 409 and stale[1]["error"] == "STALE_REVISION"

    # A reviewer with withdraw capability can append a withdrawal.
    workspace = CollabWorkspace(tmp_path / "collab.sqlite")
    collab = CollabApplication(server, workspace, lambda: AT)
    status, payload = _call(collab, "POST", "/collab/withdraw",
                             {"decisionId": "D-ACC-1", "withdrawalId": "W-1",
                              "reason": "duplicate draft"}, "reviewer")
    assert status == 201 and payload["replayed"] is False
    assert payload["withdrawal"]["generation"] == 2

    status, history = _call(server, "GET", case.path)
    assert status == 200 and history["generation"] == 2
    assert history["history"][0]["decisionId"] == "D-ACC-1"
    assert history["history"][0]["withdrawn"]["withdrawalId"] == "W-1"
    assert history["withdrawals"][0]["reason"] == "duplicate draft"
    assert store.effective_history(case.project, case.scope) == ()

    # Retrying the old decision must not resurrect a withdrawn decision.
    retry = _call(server, "POST", case.path, {"decisionId": "D-ACC-1", "action": "conditional"})
    assert retry[0] == 409 and retry[1]["error"] == "decision-withdrawn"

    # A reader lacks withdraw capability -> 403.
    denied = _call(collab, "POST", "/collab/withdraw",
                   {"decisionId": "D-ACC-1", "reason": "no right"}, "reader")
    assert denied[0] == 403 and denied[1]["error"] == "withdraw-forbidden"

def test_concurrent_writers_with_same_expected_generation_one_wins(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    scope = Scope("C3", "R1", "V1")
    store = DecisionStore(tmp_path / "race.sqlite")
    barrier = Barrier(2)

    def writer(i):
        barrier.wait()
        decision = Decision(scope, "accepted", AT, frozenset({("obj", "R1")}), author=f"w{i}")
        try:
            _, created = store.record_once("P", f"RACE-{i}", decision, expected_generation=0)
            return created
        except Exception as error:
            return type(error).__name__

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(writer, (1, 2)))
    assert sorted(map(str, results)) == ["DecisionStaleRevision", "True"]
    assert store.generation("P", scope) == 1
