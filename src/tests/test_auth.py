"""Tests for product auth (PBKDF2 passwords, cookie sessions) and capability ACL."""
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
from urllib.parse import urlencode, urlsplit

import pytest

from handover.auth import AuthStore


ROOT = Path(__file__).resolve().parents[2]
AT = datetime.fromisoformat("2026-12-24T11:59:59+00:00")


def test_password_not_plaintext_and_sessions_expire_and_revoke(tmp_path):
    path = tmp_path / "auth.sqlite"
    store = AuthStore(path)
    store.add_user("alice", "correct horse battery", role="reviewer")
    assert "correct horse battery".encode() not in path.read_bytes()
    assert store.authenticate("alice", "correct horse battery")
    assert not store.authenticate("alice", "wrong password")
    assert "withdraw" in store.capabilities("alice")

    token = store.create_session("alice", at=AT, ttl_seconds=60)
    assert store.resolve_session(token, at=AT) == "alice"
    assert store.resolve_session(token, at=AT + timedelta(seconds=61)) is None
    assert len(store.list_sessions("alice")) == 1
    store.revoke_session(token, at=AT + timedelta(seconds=2))
    assert store.resolve_session(token, at=AT + timedelta(seconds=3)) is None

    token2 = store.create_session("alice", at=AT)
    store.revoke_user("alice", at=AT)
    assert store.resolve_session(token2, at=AT) is None
    assert not store.authenticate("alice", "correct horse battery")
    assert "withdraw" not in store.capabilities("alice")


def test_capability_grant_revoke_is_targeted(tmp_path):
    store = AuthStore(tmp_path / "acl.sqlite")
    store.add_user("bob", "bobpassword", capabilities={"read"})
    assert store.capabilities("bob") == frozenset({"read"})
    store.grant_capability("bob", "withdraw")
    assert "withdraw" in store.capabilities("bob")
    store.revoke_capability("bob", "read")
    assert "read" not in store.capabilities("bob")
    with pytest.raises(ValueError):
        store.grant_capability("bob", "root")
    with pytest.raises(KeyError):
        store.grant_capability("nobody", "read")


def _request(port, method, path, body=None, headers=None, form=None):
    headers = dict(headers or {})
    data = None
    if form is not None:
        data = urlencode(form).encode(); headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode(); headers["Content-Type"] = "application/json"
    if data is not None: headers["Content-Length"] = str(len(data))
    c = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        c.request(method, path, data, headers); r = c.getresponse()
        raw = r.read().decode("utf-8"); return r.status, raw, {k.lower(): v for k, v in r.getheaders()}
    finally: c.close()


def _start(port_state, db):
    env = os.environ.copy(); env["PYTHONPATH"] = str(ROOT / "src")
    p = subprocess.Popen([sys.executable, "-B", "-m", "handover.server_local", "serve",
                          "--data-dir", str(port_state), "--auth-db", str(db), "--at", AT.isoformat()],
                         cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    q = queue.Queue(); threading.Thread(target=lambda: q.put(p.stdout.readline()), daemon=True).start()
    line = q.get(timeout=15)
    if not line:
        p.kill(); raise RuntimeError(p.stderr.read()[:1000])
    return p, json.loads(line)


def _stop(p):
    if p.poll() is None: p.terminate()
    try: p.wait(timeout=5)
    except subprocess.TimeoutExpired: p.kill()


def _cookie(set_cookie):
    assert set_cookie.startswith("ew05_session=")
    return "ew05_session=" + set_cookie.split(";", 1)[0].split("=", 1)[1]


def test_cookie_login_acl_revoke_restart(tmp_path):
    db = tmp_path / "auth.sqlite"
    store = AuthStore(db)
    store.add_user("reviewer", "reviewerpassword", role="reviewer")
    store.add_user("reader", "readerpassword", role="reader")
    p, info = _start(tmp_path / "state", db)
    port = urlsplit(info["origin"]).port
    try:
        origin = info["origin"]
        decisions = info["decisions"]
        assert _request(port, "GET", decisions)[0] == 401
        assert _request(port, "GET", decisions, headers={"X-EW05-Principal": "reviewer"})[0] == 401

        r = _request(port, "POST", "/login", form={"username": "reviewer", "password": "reviewerpassword"},
                       headers={"Origin": origin})
        assert r[0] == 303 and r[2]["location"] == "/collab?lang=en"
        cookie = _cookie(r[2]["set-cookie"]); assert "httponly" in r[2]["set-cookie"].lower()
        assert "samesite=strict" in r[2]["set-cookie"].lower()
        assert _request(port, "GET", decisions, headers={"Cookie": cookie})[0] == 200

        d = {"decisionId": "AUTH-D1", "action": "conditional", "expectedGeneration": 0}
        assert _request(port, "POST", decisions, body=d, headers={"Cookie": cookie, "Origin": origin})[0] == 201

        # reader has read but not decide/withdraw or collab write
        rr = _request(port, "POST", "/login", form={"username": "reader", "password": "readerpassword"},
                        headers={"Origin": origin})
        rcookie = _cookie(rr[2]["set-cookie"])
        assert _request(port, "GET", decisions, headers={"Cookie": rcookie})[0] == 200
        assert _request(port, "POST", decisions, body={**d, "decisionId": "READER-TRY"},
                        headers={"Cookie": rcookie, "Origin": origin})[0] == 403
        w = {"decisionId": "AUTH-D1", "withdrawalId": "W-AUTH-1", "reason": "duplicate draft"}
        assert _request(port, "POST", "/collab/withdraw", body=w,
                        headers={"Cookie": rcookie, "Origin": origin})[0] == 403
        assert _request(port, "POST", "/collab/jobs", body={"kind": "recompute-totals"},
                        headers={"Cookie": rcookie, "Origin": origin})[0] == 403
        assert _request(port, "POST", "/collab/attachments", body={"decisionId": "AUTH-D1", "name": "a", "body": "b"},
                        headers={"Cookie": rcookie, "Origin": origin})[0] == 403
        assert _request(port, "POST", "/collab/import", body={"schema": "ew05-handover-collab-export-1"},
                        headers={"Cookie": rcookie, "Origin": origin})[0] == 403

        # reviewer may withdraw; original record remains but is no longer effective
        out = _request(port, "POST", "/collab/withdraw", body=w, headers={"Cookie": cookie, "Origin": origin})
        assert out[0] == 201 and json.loads(out[1])["withdrawal"]["generation"] == 2
        assert _request(port, "POST", decisions, body=d, headers={"Cookie": cookie, "Origin": origin})[0] == 409

        # live capability revocation affects the next request (same session)
        assert _request(port, "POST", decisions,
                        body={"decisionId": "AUTH-D2", "action": "conditional", "expectedGeneration": 2},
                        headers={"Cookie": cookie, "Origin": origin})[0] == 201
        store.revoke_capability("reviewer", "withdraw")
        assert _request(port, "POST", "/collab/withdraw",
                        body={"decisionId": "AUTH-D2", "withdrawalId": "W-AUTH-2", "reason": "revoked test"},
                        headers={"Cookie": cookie, "Origin": origin})[0] == 403
        store.grant_capability("reviewer", "withdraw")
        assert _request(port, "POST", "/collab/withdraw",
                        body={"decisionId": "AUTH-D2", "withdrawalId": "W-AUTH-2", "reason": "revoked test"},
                        headers={"Cookie": cookie, "Origin": origin})[0] == 201

        # GET /logout rejected; POST /logout revokes session
        assert _request(port, "GET", "/logout", headers={"Cookie": cookie})[0] == 405
        out_req = _request(port, "POST", "/logout", headers={"Cookie": cookie, "Origin": origin})
        assert out_req[0] == 303 and "samesite=strict" in out_req[2]["set-cookie"].lower()
        assert _request(port, "GET", decisions, headers={"Cookie": cookie})[0] == 401
        # sign back in so the restart assertion checks a valid session for reviewer
        r2 = _request(port, "POST", "/login", form={"username": "reviewer", "password": "reviewerpassword"},
                        headers={"Origin": origin})
        cookie = _cookie(r2[2]["set-cookie"])

        # live user revocation then restart: old session cookie stays invalid
        store.revoke_user("reader", at=AT)
        assert _request(port, "GET", decisions, headers={"Cookie": rcookie})[0] == 401
    finally:
        _stop(p)
    p2, info2 = _start(tmp_path / "state", db)
    port2 = urlsplit(info2["origin"]).port
    try:
        assert _request(port2, "GET", info2["decisions"], headers={"Cookie": rcookie})[0] == 401
        assert _request(port2, "GET", info2["decisions"], headers={"Cookie": cookie})[0] == 200
    finally:
        _stop(p2)