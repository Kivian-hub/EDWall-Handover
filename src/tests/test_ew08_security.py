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
def _serve(tmp_path, auth_db=None, principal="reviewer", journal=False):
    state = tmp_path / "state"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    command = [sys.executable, "-B", "-m", "handover.server_local", "serve",
               "--data-dir", str(state), "--at", AT.isoformat()]
    if journal:
        command.append("--support-journal")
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

def test_retry_receipts_are_atomic_and_scoped(tmp_path):
    with _serve(tmp_path) as (port, info):
        def submit(path, body, key, status):
            response, raw, _ = _request(port, "POST", path, body=body, headers={
                "Origin": info["origin"], "Idempotency-Key": key})
            assert response == status, raw
            return json.loads(raw)
        submit(info["decisions"], {"action":"conditional", "decisionId":"Study-06"}, "unused", 201)
        note = {"decisionId":"Study-06", "body":"same text", "name":"Report"}
        path = "/collab/attachments"
        item = submit(path, note, "issue-1", 201)
        assert submit(path, note, "issue-1", 200) == item
        submit(path, {**note, "body":"changed"}, "issue-1", 409)
        submit(path, {**note, "name":"X"*121}, "issue-2", 400)
        assert submit(path, {**note, "name":"X"*120}, "issue-2", 201)["name"] == "X"*120
        data = json.loads(_request(port,"GET","/collab/export")[1])
        for path, payload, key in [("/collab/import", data, "register-1"), ("/collab/jobs", {}, "run-1")]:
            result = submit(path, payload, key, 201)
            assert submit(path, payload, key, 200)["id"] == result["id"]
        submit("/collab/import", data, "issue-1", 409)
        assert len(json.loads(_request(port,"GET","/collab/imports")[1])["imports"]) == 1
    with _serve(tmp_path) as (port, info):
        assert submit("/collab/attachments", note, "issue-1", 200) == item
    with _serve(tmp_path, principal="reader") as (port, info):
        submit("/collab/attachments", note, "issue-1", 403)


def test_failure_reference_is_local_and_optional(tmp_path):
    import re
    with _serve(tmp_path, principal=None) as (port, info):
        assert "handover-reference" not in _request(port, "GET", "/collab")[2]
        assert not (tmp_path / "state/support.sqlite").exists()
    with _serve(tmp_path, journal=True, principal=None) as (port, info):
        status, raw, headers = _request(port, "GET", "/collab?q=secret-marker")
        assert status == 401 and json.loads(raw) == {"error":"authentication-required"}
        ref = headers["handover-reference"]
        assert re.fullmatch(r"[0-9]{6}-[0-9]{6}-[0-9]{6}", ref)
    from handover.support_journal import find
    journal = tmp_path / "state/support.sqlite"
    assert find(journal, ref)["status"] == 401
    assert find(journal, ref)["step"] == "workspace"
    assert b"secret-marker" not in journal.read_bytes()
    assert find(journal, "111111-000000-999999") is None



def test_browser_withdrawal_explains_refusal_and_keeps_machine_reference(tmp_path):
    with _serve(tmp_path, journal=True) as (port, info):
        headers = {"Origin": info["origin"], "Accept":"text/html"}
        data = {"decisionId":"Check-01", "action":"conditional"}
        assert _request(port, "POST", info["decisions"], body=data, headers=headers)[0] == 201
        for lang in ("en", "ru"):
            url = "/collab/withdraw?lang=" + lang
            result, html, meta = _request(port, "POST", url,
                form={"decisionId":"Check-01", "reason":"  "}, headers=headers)
            assert result == 400 and 'role="alert"' in html and 'Handover.txt' in html
            assert ("Enter a reason" if lang == "en" else "Укажите причину") in html
            assert "withdrawal_id" not in html and meta["handover-reference"]
        code, _, meta = _request(port, "POST", url + "&ui=eims&theme=dark",
            form={"decisionId":"Check-01","reason":"Replaced"}, headers=headers)
        assert code == 303 and "ui=eims" in meta["location"] and "theme=dark" in meta["location"]
        html = _request(port, "GET", "/collab?lang=ru")[1]
        assert "отозвано" in html and "Replaced" in html and "wd-Check-01" not in html
        original = json.loads(_request(port, "GET", info["decisions"])[1])
        assert original["withdrawals"][0]["withdrawalId"] == "wd-Check-01"

def test_unkeyed_attachment_retry_is_atomic_after_relogin(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    db = tmp_path / "accounts.sqlite"
    accounts = AuthStore(db)
    for user in ("reviewer", "second"):
        accounts.add_user(user, "ew08-csrf-password", role="reviewer")
    path = "/collab/attachments"
    data = {"decisionId": "Review-001", "name": "Pump-007.txt", "body": "Строка № 1\n"}
    with _serve(tmp_path, auth_db=db) as (port, info):
        headers = {"Origin": info["origin"], "Cookie": _login(port, info["origin"])}
        assert _request(port, "POST", info["decisions"], body={
            "action": "conditional", "decisionId": data["decisionId"]}, headers=headers)[0] == 201
        with ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(lambda _: _request(port, "POST", path, body=data, headers=headers), range(4)))
        assert sorted(r[0] for r in results) == [200, 200, 200, 201]
        original = json.loads(results[0][1])
        assert all(json.loads(r[1]) == original for r in results)
        assert _request(port, "POST", "/logout", headers=headers)[0] == 303
        assert _request(port, "POST", path, body=data, headers=headers)[0] == 401

    with _serve(tmp_path, auth_db=db) as (port, info):
        headers = {"Origin": info["origin"], "Cookie": _login(port, info["origin"])}
        def post(payload, status, **extra):
            code, raw, _ = _request(port, "POST", path, body=payload, headers={**headers, **extra})
            assert code == status
            return json.loads(raw)

        assert post(data, 200) == original
        newer = post(data, 201, **{"Idempotency-Key": "copy-1"})
        assert newer != original and post(data, 200, **{"Idempotency-Key": "copy-1"}) == newer
        assert post(data, 200) == original
        assert post({**data, "body": data["body"].strip()}, 201) != original
        assert post({**data, "name": data["name"].lower()}, 201) != original
        assert post(data, 201, Cookie=_login(port, info["origin"], "second"))["createdBy"] == "second"
        accounts.revoke_capability("reviewer", "decide")
        accounts.revoke_capability("reviewer", "withdraw")
        assert post(data, 403) == {"error": "write-forbidden"}
        assert _request(port, "GET", original["link"], headers=headers)[1] == data["body"]
        assert len(json.loads(_request(port, "GET", path, headers=headers)[1])["attachments"]) == 5


def test_existing_unkeyed_copies_are_not_silently_selected(tmp_path):
    import sqlite3
    from contextlib import closing

    payload = {"decisionId": "R-1", "name": "Pump 001.txt", "body": "Keep both"}
    path = "/collab/attachments"
    with _serve(tmp_path) as (port, info):
        headers = {"Origin": info["origin"]}
        assert _request(port, "POST", info["decisions"], body={
            "action": "conditional", "decisionId": "R-1"}, headers=headers)[0] == 201
    # A database saved before retry numbers existed.
    with closing(sqlite3.connect(tmp_path / "state/collab.sqlite")) as db, db:
        db.executemany("INSERT INTO attachments VALUES (?,?,?,?,?,?)",
                       [(identifier, "R-1", payload["name"], payload["body"], "reviewer", AT.isoformat())
                        for identifier in ("att-001", "att-002")])
    with _serve(tmp_path, journal=True) as (port, info):
        headers = {"Origin": info["origin"]}
        status, raw, _ = _request(port, "POST", path, body=payload, headers=headers)
        assert status == 409 and json.loads(raw) == {"error": "ambiguous-attachment"}
        for lang, words in (("ru", "несколько одинаковых вложений"), ("en", "multiple identical attachments")):
            status, page, meta = _request(port, "POST", path + "?lang=" + lang, body=payload,
                                          headers={**headers, "Accept": "text/html"})
            assert status == 409 and 'role="alert"' in page and words in page
            assert "ambiguous-attachment" not in page and meta["handover-reference"] in page
            assert page.count('href="/collab/attachments/') == 2
        assert [i["id"] for i in json.loads(_request(port, "GET", path)[1])["attachments"]] == ["att-001", "att-002"]
        assert _request(port, "POST", path, body=payload, headers={**headers, "Idempotency-Key": "new"})[0] == 201


def test_unkeyed_import_keeps_original_and_explicit_new_operation(tmp_path):
    with _serve(tmp_path) as (port, info):
        data = json.loads(_request(port, "GET", "/collab/export")[1])
        headers = {"Origin": info["origin"]}
        def submit(key=None):
            return _request(port, "POST", "/collab/import", body=data, headers={
                **headers, **({"Idempotency-Key": key} if key else {})})[:2]
        code, first = submit()
        assert code == 201
        assert submit() == (200, first)
        code, second = submit("recheck")
        assert code == 201 and first != second
        assert submit() == (200, first) and submit("recheck") == (200, second)
        assert len(json.loads(_request(port, "GET", "/collab/imports")[1])["imports"]) == 2

def test_legacy_html_answers_are_readable_and_keep_api_format(tmp_path):
    with _serve(tmp_path, journal=True) as (port, info):
        origin = {"Origin": info["origin"]}
        assert _request(port, "POST", info["decisions"], body={
            "action": "conditional", "decisionId": "R-3"}, headers=origin)[0] == 201
        path = "/collab/attachments"
        data = {"decisionId": "R-3", "name": "Valve.txt", "body": "Trial A"}
        for text, status, key in (("Trial A", 201, None), ("Trial A", 201, "copy"), ("Trial B", 201, None)):
            headers = {**origin, **({"Idempotency-Key": key} if key else {})}
            assert _request(port, "POST", path, body={**data, "body": text}, headers=headers)[0] == status
        exported = json.loads(_request(port, "GET", "/collab/export")[1])
        assert all("checksum" not in entry for entry in exported["attachments"])
        for lang, same, different in (("ru", "Есть точная копия", "Содержимое отличается"),
                                      ("en", "Identical copy found", "Different contents")):
            for payload, code, key in [(data, 200, None), ({**data, "body": "other"}, 409, "copy"),
                                        ({**data, "name": " "}, 400, None), ({**data, "decisionId": "missing"}, 422, None)]:
                headers = {**origin, "Accept": "text/html", **({"Idempotency-Key": key} if key else {})}
                status, page, extra = _request(port, "POST", path + "?lang=" + lang, body=payload, headers=headers)
                assert status == code and extra["content-type"].startswith("text/html")
                assert page.count(same) == 2 and page.count(different) == 1
                assert ('role="status"' if status == 200 else 'role="alert"') in page
                assert "operation-content-changed" not in page and "unknown-decision" not in page
        assert json.loads(_request(port, "GET", "/collab/export")[1]) == exported


def test_incomplete_form_cannot_withdraw_a_decision(tmp_path):
    from io import BytesIO
    from handover.collaboration import CollabApplication

    form = b"decisionId=Record&reason=Review"
    assert CollabApplication.read_form({"wsgi.input": BytesIO(form), "CONTENT_LENGTH": str(len(form) + 1)}) is None
    body = b'{"body":"\\ud800"}'
    assert CollabApplication.read_json({"wsgi.input": BytesIO(body), "CONTENT_LENGTH": str(len(body))}) is None
