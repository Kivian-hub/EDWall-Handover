"""Regression checks for the local scoped Supply profile lifecycle."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import sqlite3
from types import SimpleNamespace

import pytest

from handover.auth import AuthStore
from handover.supply_access import current_link, historical_author, manage


def test_profile_desk_requires_a_named_technical_assignment():
    from handover.epc_http import Application

    def request(token, at, data):
        if token == "admin" and data == {"action": "inspectProfile", "account": "NPS-R13"}:
            return {}
        if token == "reader" and data == {"action": "view"}:
            return {}
        raise PermissionError

    app = Application(SimpleNamespace(project="NPS", request=request, audit_preflight=lambda: None), supply=True)
    def visit(user, token):
        status = []
        page = b"".join(app({"REMOTE_USER": user, "PATH_INFO": "/intake", "REQUEST_METHOD": "GET"},
                            lambda code, headers: status.append(code), token, None))
        return status[0][:3], page
    code, page = visit("NPS-R17", "admin")
    assert code == "200" and b'id="profiles"' in page and b'id="audit-package"' not in page
    assert visit("KOT-R17", "admin")[0] == "403"
    assert visit("NPS-R17", "reader")[0] == "403"
    assert b'id="profiles"' not in visit("NPS-R13", "reader")[1]


def test_training_enrolment_has_no_global_permissions(tmp_path):
    from handover.enrol import create_accounts
    auth = AuthStore(tmp_path / "auth.sqlite")
    logins = create_accounts(auth, "NPS", ["R13","R14","R15","R17"])
    assert sorted(logins) == ["NPS-R13","NPS-R14","NPS-R15","NPS-R17"]
    for name, password in logins.items():
        assert auth.authenticate(name, password) and not auth.capabilities(name)
    with pytest.raises(PermissionError):
        create_accounts(auth, "NPS", ["R13"])
    with pytest.raises(PermissionError):
        create_accounts(auth, "KOT", ["R05"])


@pytest.mark.parametrize("role", ["R13", "R14", "R15"])
def test_reinstatement_preserves_assignment_but_retires_sessions_and_links(tmp_path, role):
    at = datetime.now(timezone.utc)
    store = AuthStore(tmp_path / "auth.sqlite")
    name = "NPS-"+role
    admin = "NPS-R17"
    for account in (name, admin):
        store.add_user(account, "training-only", role="scoped")
    app = SimpleNamespace(accounts={role:name}, users={name:role}, project="NPS", pin="a"*64,
                          subject={"project":"NPS"})
    old = store.create_session(name, at=at)
    request = {"account":name,"action":"inspectProfile"}
    with closing(sqlite3.connect(store.path)) as db, db:
        with pytest.raises(PermissionError):
            manage(db, app, name, request, at)
        initial = manage(db, app, admin, request, at)
        revoke = dict(request, action="revokeProfile", profile=initial["profile"], previous=None, requestId="1")
        revoked = manage(db, app, admin, revoke, at)
        assert manage(db, app, admin, revoke, at)["replayed"]
        assert historical_author(db,app,name,(at-timedelta(seconds=1)).isoformat())
        assert not historical_author(db,app,name,(at+timedelta(seconds=1)).isoformat())
    assert not store.authenticate(name, "training-only")
    with closing(sqlite3.connect(store.path)) as db, db:
        restore = dict(revoke, action="restoreProfile", previous=revoked["event"]["id"], requestId="2")
        for change in ({"role":"R17"},{"scopeSha256":"b"*64},{"globalPermissions":["read"]}):
            with pytest.raises(PermissionError):
                manage(db,app,admin,dict(restore,profile=dict(initial["profile"],**change)),at)
        restored = manage(db, app, admin, restore, at)["event"]
        assert restored["profile"] == initial["profile"]
        old_link = dict(subject=app.subject,action="exportView",name="summary")
        with pytest.raises(PermissionError):
            current_link(db,app,name,old_link)
        _,link = current_link(db,app,name,dict(action="view"))
        assert current_link(db,app,name,dict(old_link,subject=link))[0] == old_link
        second = dict(revoke, previous=restored["id"], requestId="3")
        again = manage(db,app,admin,second,at)["event"]
        with pytest.raises(PermissionError):
            manage(db,app,admin,restore,at)
        manage(db,app,admin,dict(restore,previous=again["id"],requestId="4"),at)
        with pytest.raises(PermissionError):
            current_link(db,app,name,dict(old_link,subject=link))
    assert store.authenticate(name, "training-only")
    assert not store.capabilities(name)
    assert store.resolve_session(old,at=at) is None
    assert store.resolve_session(store.create_session(name,at=at),at=at) == name

