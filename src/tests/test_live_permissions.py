"""Live permissions, revision checks and retry behaviour on independent training cases."""

from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
import json

import pytest

from handover import server_local
from handover.collaboration import CollabApplication, CollabWorkspace
from test_withdrawal import AT, _call, _server
from test_ew08_security import _request, _serve


def test_no_exception_means_no_exception_command(tmp_path):
    server, _, case = _server(tmp_path)
    server.case = replace(case, proposal=None, allowed_policy_id="")
    assert server.allowed_actions("reviewer") == ("full",)


def test_named_training_accounts_use_grants_instead_of_names():
    for role, actions in server_local.TRANSFER_PERMISSIONS.items():
        assert server_local.transfer_actions(role, {"read"}) == frozenset()
        assert server_local.transfer_actions("reader", {"rehearsal-" + a for a in actions}) == actions
        assert server_local.transfer_actions(role, None) == actions


def test_entry_keeps_the_generation_that_was_on_screen(tmp_path):
    with _serve(tmp_path) as (port, info):
        headers = {"Origin": info["origin"]}
        status, page, _ = _request(port, "GET", info["form"])
        assert status == 200 and 'name="expectedGeneration" value="0"' in page
        first = dict(decisionId="D1", action="conditional", expectedGeneration="0")
        assert _request(port, "POST", info["form"], form=first, headers=headers)[0] == 201
        assert _request(port, "POST", info["form"], form=first, headers=headers)[0] == 200
        for lang, hint in [("en", "history changed"), ("ru", "История решений изменилась")]:
            status, page, _ = _request(port, "POST", info["form"] + "?lang=" + lang, headers=headers,
                                        form={**first, "decisionId": "D2"})
            assert status == 409 and hint in page and "STALE_REVISION" not in page
            assert 'name="expectedGeneration" value="1"' in page and 'value="D2"' in page
        history = json.loads(_request(port, "GET", info["decisions"])[1])
        assert [e["decisionId"] for e in history["history"]] == ["D1"]


@pytest.mark.parametrize("field,value,status,reason", [
    ("project", "Separate-training-project", 403, "project-forbidden"),
    ("revision", "Separate-edition", 409, "STALE_REVISION"),
])
def test_import_must_match_the_current_project_and_revision(tmp_path, field, value, status, reason):
    server, _, _ = _server(tmp_path)
    app = CollabApplication(server, CollabWorkspace(tmp_path / "collab.sqlite"), lambda: AT)
    data = app.export_payload()
    del data["contentSha256"]
    data[field] = value
    data["contentSha256"] = sha256(
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert _call(app, "POST", "/collab/import", data) == (status, {"error": reason})
    assert app.workspace.list_imports() == []


def test_withdrawal_retry_does_not_replace_original_time(tmp_path):
    server, store, case = _server(tmp_path)
    assert _call(server, "POST", case.path, dict(decisionId="D1", action="conditional"))[0] == 201
    fields = dict(withdrawal_id="W-1", actor="reviewer", reason="New evidence", expected_generation=1)
    first, created = store.withdraw(case.project, case.scope, "D1", at=AT, **fields)
    assert created
    replay, created = store.withdraw(case.project, case.scope, "D1", at=AT + timedelta(minutes=3), **fields)
    assert not created and replay == first
    assert store.withdrawals(case.project, case.scope) == [
        {key: value for key, value in first.items() if key != "generation"}]


@pytest.mark.parametrize("language,required,denied", [
    ("en", "Sign in to open this page.", "This page is unavailable."),
    ("ru", "Войдите, чтобы открыть эту страницу.", "Страница недоступна."),
])
def test_stale_withdrawal_form_respects_html_and_programmatic_responses(tmp_path, language, required, denied):
    from handover.auth import AuthStore
    from test_ew08_security import _login

    db = tmp_path / "accounts.sqlite"
    store = AuthStore(db)
    store.add_user("reviewer", "local sample password", role="reviewer")
    with _serve(tmp_path, auth_db=db, journal=True) as (port, info):
        cookie = _login(port, info["origin"], password="local sample password")
        store.revoke_capability("reviewer", "read")
        for identity, expected, hint, code in [
            ({}, 401, required, "authentication-required"),
            ({"Cookie": cookie}, 403, denied, "forbidden"),
        ]:
            headers = {"Origin": info["origin"], "Accept": "text/html,application/xhtml+xml", **identity}
            payload = {"decisionId": "Unpublished-001", "reason": "Private draft"}
            url = "/collab/withdraw?lang=" + language + "&theme=dark"
            status, page, fields = _request(port, "POST", url, form=payload, headers=headers)
            assert status == expected and fields["content-type"].startswith("text/html")
            assert fields["cache-control"] == "no-store" and fields["handover-reference"] in page
            assert hint in page and 'data-theme="dark"' in page
            assert code not in page and all(value not in page for value in payload.values())
            status, raw, fields = _request(port, "POST", url, body=payload, headers=headers)
            assert status == expected and json.loads(raw) == {"error": code}
            assert fields["content-type"].startswith("application/json")
