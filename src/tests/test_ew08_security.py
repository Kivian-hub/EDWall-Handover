"""EW-08 security regression cases: Origin/CSRF, input limits, path lookup, pinned archive digest."""
from contextlib import contextmanager
from datetime import datetime
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
from urllib.parse import urlencode, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from handover.auth import AuthStore


ROOT = Path(__file__).resolve().parents[2]
AT = datetime.fromisoformat("2026-12-24T11:59:59+00:00")


def _request(port, method, path, body=None, form=None, headers=None):
    headers = dict(headers or {})
    data = None
    if form is not None:
        data = urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if data is not None:
        headers["Content-Length"] = str(len(data))
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(method, path, data, headers)
        response = connection.getresponse()
        raw = response.read().decode("utf-8")
        return response.status, raw, {k.lower(): v for k, v in response.getheaders()}
    finally:
        connection.close()


@contextmanager
def _serve(tmp_path, auth_db=None, principal="reviewer"):
    state = tmp_path / "state"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    command = [sys.executable, "-B", "-m", "handover.server_local", "serve",
               "--data-dir", str(state), "--at", AT.isoformat()]
    if auth_db is not None:
        command += ["--auth-db", str(auth_db)]
    elif principal:
        command += ["--principal", principal]
    p = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    q = queue.Queue()
    threading.Thread(target=lambda: q.put(p.stdout.readline()), daemon=True).start()
    line = q.get(timeout=15)
    if not line:
        p.kill()
        raise RuntimeError(p.stderr.read()[:1000])
    info = json.loads(line)
    try:
        yield urlsplit(info["origin"]).port, info
    finally:
        if p.poll() is None:
            p.terminate()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()


def _login(port, origin, username="reviewer", password="ew08-csrf-password"):
    status, _, headers = _request(port, "POST", "/login",
                                  form={"username": username, "password": password},
                                  headers={"Origin": origin})
    assert status == 303
    set_cookie = headers["set-cookie"]
    assert "HttpOnly" in set_cookie and "SameSite=Strict" in set_cookie and "Path=/" in set_cookie
    return "ew05_session=" + set_cookie.split(";", 1)[0].split("=", 1)[1]


def test_html_forms_keep_same_origin_on_browser_posts(tmp_path):
    # With no-referrer, Chromium sends Origin: null on form POST and even a
    # legitimate login fails the exact-origin check. Do not allow null origins.
    auth_db = tmp_path / "auth.sqlite"
    AuthStore(auth_db).add_user("reviewer", "ew08-csrf-password", role="reviewer")
    with _serve(tmp_path, auth_db=auth_db) as (port, info):
        status, _, headers = _request(port, "GET", "/login?lang=ru&theme=dark")
        assert status == 200 and headers["referrer-policy"] == "same-origin"
        fields = {"username": "reviewer", "password": "bad"}
        assert _request(port, "POST", "/login", form=fields, headers={"Origin": "null"})[0] == 403
        status, _, headers = _request(port, "POST", "/login", form=fields, headers={"Origin": info["origin"]})
        assert status == 401 and headers["referrer-policy"] == "same-origin"
        cookie = _login(port, info["origin"])
        status, _, headers = _request(port, "GET", "/collab", headers={"Cookie": cookie})
        assert status == 200 and headers["referrer-policy"] == "same-origin"


def test_origin_csrf_rejection_on_cookie_authenticated_state_change(tmp_path):
    auth_db = tmp_path / "auth.sqlite"
    AuthStore(auth_db).add_user("reviewer", "ew08-csrf-password", role="reviewer")
    with _serve(tmp_path, auth_db=auth_db) as (port, info):
        origin = info["origin"]
        cookie = _login(port, origin)
        payload = {"kind": "recompute-totals"}
        status, raw, _ = _request(port, "POST", "/collab/jobs", body=payload, headers={"Cookie": cookie})
        assert status == 403 and json.loads(raw)["error"] == "invalid-origin"
        for bad_origin in ("https://evil.invalid", f"{origin}.evil.invalid", "null", "https://127.0.0.1:" + str(port)):
            status, raw, _ = _request(port, "POST", "/collab/jobs", body=payload,
                                      headers={"Cookie": cookie, "Origin": bad_origin})
            assert status == 403 and json.loads(raw)["error"] == "invalid-origin", bad_origin
        status, raw, _ = _request(port, "GET", "/collab/summary", headers={"Cookie": cookie})
        assert status == 200 and json.loads(raw)["jobs"] == 0
        status, raw, _ = _request(port, "POST", "/collab/jobs", body=payload,
                                  headers={"Cookie": cookie, "Origin": origin})
        assert status == 201 and json.loads(raw)["kind"] == "recompute-totals"


def test_collab_lookup_is_database_only_for_traversal_like_ids(tmp_path):
    with _serve(tmp_path) as (port, info):
        attempts = [
            "/collab/attachments/..%2f..%2fauth.sqlite",
            "/collab/attachments/%2Fetc%2Fpasswd",
            "/collab/attachments/C:%5CWindows%5Cwin.ini",
            "/collab/jobs/..%2f..%2fetc%2fpasswd",
            "/collab/jobs/%2Fetc%2Fpasswd",
            "/collab/attachments/att-doesnotexist",
        ]
        for path in attempts:
            status, raw, _ = _request(port, "GET", path)
            assert status == 404 and json.loads(raw)["error"] == "not-found", path
            assert "root:" not in raw and "SQLite format" not in raw and "[fonts]" not in raw
        status, _, _ = _request(port, "GET", "/collab")
        assert status == 200


def test_import_rejects_zip_bytes_malformed_json_and_oversize_without_state_change(tmp_path):
    with _serve(tmp_path) as (port, info):
        origin = info["origin"]
        zip_path = tmp_path / "looks-like.zip"
        with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("x.txt", "x")
        zip_bytes = zip_path.read_bytes()
        cases = [(zip_bytes, "application/zip"), (b"{not json", "application/json"),
                 (b'{"x":"' + b"a" * 65536 + b'"}', "application/json")]
        for raw, ctype in cases:
            c = HTTPConnection("127.0.0.1", port, timeout=5)
            c.request("POST", "/collab/import", raw,
                      {"Content-Type": ctype, "Content-Length": str(len(raw)), "Origin": origin})
            r = c.getresponse(); body = r.read().decode("utf-8"); c.close()
            assert r.status == 400 and json.loads(body)["error"] == "invalid-export-format", (ctype, len(raw))
        status, raw, _ = _request(port, "GET", "/collab/imports")
        assert status == 200 and json.loads(raw)["imports"] == []
        status, raw, _ = _request(port, "GET", "/collab/attachments")
        assert status == 200 and json.loads(raw)["attachments"] == []


def test_import_count_mismatch_and_attachment_missing_fields_rejected(tmp_path):
    from hashlib import sha256
    with _serve(tmp_path) as (port, info):
        origin = info["origin"]
        malformed_export = {"schema": "ew05-handover-collab-export-1", "project": "HO-SYN-01",
                            "revision": "AU-02", "decisions": [], "attachments": [],
                            "withdrawals": [], "totals": {"decisions": 1, "attachments": 0}}
        status, raw, _ = _request(port, "POST", "/collab/import", body=malformed_export,
                                  headers={"Origin": origin})
        assert status == 422 and json.loads(raw)["error"] == "checksum-required"
        malformed_export["contentSha256"] = sha256(
            json.dumps(malformed_export, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        status, raw, _ = _request(port, "POST", "/collab/import", body=malformed_export,
                                  headers={"Origin": origin})
        assert status == 422 and json.loads(raw)["error"] == "import-count-mismatch"
        status, raw, _ = _request(port, "POST", "/collab/attachments",
                                  body={"decisionId": "missing", "name": "x", "body": "x"},
                                  headers={"Origin": origin})
        assert status == 422 and json.loads(raw)["error"] == "unknown-decision"
        status, raw, _ = _request(port, "GET", "/collab/attachments")
        assert status == 200 and json.loads(raw)["attachments"] == []


def test_decision_post_accepts_json_with_charset(tmp_path):
    with _serve(tmp_path) as (port, info):
        raw = json.dumps({"decisionId": "CHARSET-1", "action": "conditional", "expectedGeneration": 0}).encode()
        c = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            c.request("POST", info["decisions"], raw, {
                "Content-Type": "application/json; charset=utf-8",
                "Content-Length": str(len(raw)),
                "Origin": info["origin"],
            })
            r = c.getresponse()
            body = r.read().decode("utf-8")
        finally:
            c.close()
        assert r.status == 201 and json.loads(body)["decisionId"] == "CHARSET-1"


def test_collab_jobs_cap_returns_429(tmp_path):
    from handover.collaboration import CollabWorkspace, MAX_ACTIVE_JOBS
    ws = CollabWorkspace(tmp_path / "jobs.sqlite")
    for i in range(MAX_ACTIVE_JOBS):
        ws.start_job(f"j-{i}", "reviewer", AT)
    with pytest.raises(RuntimeError, match="too-many-active-jobs"):
        ws.start_job("overflow", "reviewer", AT)


def test_build_server_bundle_rejects_unpinned_zip_before_reading_archive(tmp_path, monkeypatch):
    from handover import build_server_bundle as builder
    bomb = tmp_path / "ct3-bomb.zip"
    with ZipFile(bomb, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("src/edwall_contracts/evil.py", b"0" * 4_000_000)
    assert bomb.stat().st_size < 100_000  # high compressibility, untrusted until digest pin passes
    monkeypatch.setattr(builder, "CT3_ARCHIVE", bomb)
    out = tmp_path / "server.zip"
    with pytest.raises(ValueError, match="digest mismatch"):
        builder.build(out)
    assert not out.exists()