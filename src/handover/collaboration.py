"""Training-only collaboration workspace for the local Handover Server rehearsal."""

from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from http import HTTPStatus
import json
from pathlib import Path
import sqlite3
import threading
import time
from urllib.parse import parse_qs, quote
import uuid

from .decision_store import DecisionConflict, DecisionStaleRevision
from .ui_theme import AUTO_DARK_CSS, parse_preferences, theme_suffix, theme_links


def _utc(at):
    if at.tzinfo is None:
        raise ValueError("Timezone-aware time required")
    return at.astimezone(timezone.utc).isoformat()


def _response(start_response, status, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    start_response(f"{status.value} {status.phrase}", [
        ("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(body))),
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer")])
    return [body]


def _html_response(start_response, status, html):
    body = html.encode("utf-8")
    start_response(f"{status.value} {status.phrase}", [
        ("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body))),
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
        ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")])
    return [body]


MAX_ACTIVE_JOBS = 4


class CollabWorkspace:
    def __init__(self, path, stats_provider=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.stats_provider = stats_provider
        self._job_slots = threading.BoundedSemaphore(MAX_ACTIVE_JOBS)
        with closing(self._db()) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS attachments (
                id TEXT PRIMARY KEY, decision_id TEXT NOT NULL, name TEXT NOT NULL,
                body TEXT NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL,
                created_by TEXT NOT NULL, created_at TEXT NOT NULL, finished_at TEXT, result TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS imports (
                id TEXT PRIMARY KEY, source_sha256 TEXT NOT NULL, decisions INTEGER NOT NULL,
                attachments INTEGER NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL)""")

    def _db(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA busy_timeout=5000")
        return db

    def add_attachment(self, decision_id, name, body, user, at):
        if not decision_id or not name or not body:
            raise ValueError("attachment requires decisionId, name, body")
        aid = "att-" + uuid.uuid4().hex[:12]
        with closing(self._db()) as db, db:
            db.execute("INSERT INTO attachments VALUES (?,?,?,?,?,?)",
                       (aid, decision_id, name[:120], body, user, _utc(at)))
        return next(x for x in self.list_attachments() if x["id"] == aid)

    def list_attachments(self, decision_id=None):
        with closing(self._db()) as db:
            if decision_id:
                rows = db.execute("SELECT id,decision_id,name,body,created_by,created_at FROM attachments WHERE decision_id=? ORDER BY rowid", (decision_id,)).fetchall()
            else:
                rows = db.execute("SELECT id,decision_id,name,body,created_by,created_at FROM attachments ORDER BY rowid").fetchall()
        return [{"id": r[0], "decisionId": r[1], "name": r[2], "bytes": len(r[3].encode()),
                 "createdBy": r[4], "createdAt": r[5], "link": "/collab/attachments/" + r[0]} for r in rows]

    def get_attachment(self, aid):
        with closing(self._db()) as db:
            r = db.execute("SELECT id,decision_id,name,body,created_by,created_at FROM attachments WHERE id=?", (aid,)).fetchone()
        if not r: return None
        return {"id": r[0], "decisionId": r[1], "name": r[2], "body": r[3], "createdBy": r[4], "createdAt": r[5]}

    def record_import(self, source_sha256, decisions, attachments, user, at):
        iid = "imp-" + uuid.uuid4().hex[:12]
        with closing(self._db()) as db, db:
            db.execute("INSERT INTO imports VALUES (?,?,?,?,?,?)",
                       (iid, source_sha256, decisions, attachments, user, _utc(at)))
        return {"id": iid, "sourceSha256": source_sha256, "decisions": decisions,
                "attachments": attachments, "createdBy": user, "createdAt": _utc(at)}

    def list_imports(self):
        with closing(self._db()) as db:
            rows = db.execute("SELECT id,source_sha256,decisions,attachments,created_by,created_at FROM imports ORDER BY rowid DESC").fetchall()
        return [{"id": r[0], "sourceSha256": r[1], "decisions": r[2], "attachments": r[3],
                 "createdBy": r[4], "createdAt": r[5]} for r in rows]

    def start_job(self, kind, user, at):
        if not self._job_slots.acquire(blocking=False):
            raise RuntimeError("too-many-active-jobs")
        jid = "job-" + uuid.uuid4().hex[:12]
        try:
            with closing(self._db()) as db, db:
                db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,NULL,NULL)", (jid, kind[:60], "queued", user, _utc(at)))
            threading.Thread(target=self._run_job, args=(jid,), daemon=True).start()
        except Exception:
            self._job_slots.release()
            raise
        return self.get_job(jid)

    def _run_job(self, jid):
        try:
            time.sleep(0.25)
            with closing(self._db()) as db, db:
                db.execute("UPDATE jobs SET status='running' WHERE id=?", (jid,))
            time.sleep(0.35)
            result = self.stats_provider() if self.stats_provider else {"ok": True}
            with closing(self._db()) as db, db:
                db.execute("UPDATE jobs SET status='complete', finished_at=?, result=? WHERE id=?",
                           (_utc(datetime.now(timezone.utc)), json.dumps(result, sort_keys=True), jid))
        except Exception as exc:  # training-only job surface; expose failure clearly
            with closing(self._db()) as db, db:
                db.execute("UPDATE jobs SET status='failed', result=? WHERE id=?", (json.dumps({"error": str(exc)}), jid))
        finally:
            self._job_slots.release()

    def get_job(self, jid):
        with closing(self._db()) as db:
            r = db.execute("SELECT id,kind,status,created_by,created_at,finished_at,result FROM jobs WHERE id=?", (jid,)).fetchone()
        if not r: return None
        return {"id": r[0], "kind": r[1], "status": r[2], "createdBy": r[3], "createdAt": r[4],
                "finishedAt": r[5], "result": json.loads(r[6]) if r[6] else None}

    def list_jobs(self):
        with closing(self._db()) as db:
            rows = db.execute("SELECT id FROM jobs ORDER BY rowid DESC LIMIT 5").fetchall()
        return [self.get_job(r[0]) for r in rows]


class CollabApplication:
    """A minimal training read/write workspace around the existing decision store."""

    def __init__(self, decisions, workspace, clock):
        self.decisions = decisions
        self.workspace = workspace
        self.clock = clock
        self.tokens = (Path(__file__).with_name("portable") / "tokens.css").read_text(encoding="utf-8")

    def history(self):
        return self.decisions.store.history(self.decisions.case.project, self.decisions.case.scope)

    def allowed(self, environ):
        user = environ.get("REMOTE_USER")
        return user if user and "read" in self.decisions.permissions.get(user, frozenset()) else None

    def can_write(self, user):
        return bool(self.decisions.permissions.get(user, frozenset()) & {"decide", "withdraw", "admin"})

    def __call__(self, environ, start_response):
        user = self.allowed(environ)
        if not user:
            return _response(start_response, HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        path = environ.get("PATH_INFO", "")
        method = environ.get("REQUEST_METHOD", "GET")
        if path == "/collab" and method == "GET":
            qs = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True)
            q = qs.get("q", [""])[0].strip()[:120]
            lang, theme = parse_preferences(environ)
            return self.page(start_response, user, q, lang, theme)
        if path == "/collab/summary" and method == "GET":
            return _response(start_response, HTTPStatus.OK, self.totals())
        if path == "/collab/export" and method == "GET":
            payload = self.export_payload()
            body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
            start_response("200 OK", [("Content-Type", "application/json; charset=utf-8"),
                ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                ("Content-Disposition", "attachment; filename=handover-collab-export.json")])
            return [body]
        if path == "/collab/import" and method == "POST":
            if not self.can_write(user):
                return _response(start_response, HTTPStatus.FORBIDDEN, {"error": "write-forbidden"})
            data = self.read_json(environ)
            if not isinstance(data, dict) or data.get("schema") != "ew05-handover-collab-export-1":
                return _response(start_response, HTTPStatus.BAD_REQUEST, {"error": "invalid-export-format"})
            expected_sha = data.get("contentSha256")
            if not isinstance(expected_sha, str) or not expected_sha:
                return _response(start_response, HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "checksum-required"})
            body = {k: v for k, v in data.items() if k != "contentSha256"}
            actual = sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            if expected_sha != actual:
                return _response(start_response, HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "checksum-mismatch"})
            ds = data.get("decisions"); ats = data.get("attachments")
            if not isinstance(ds, list) or not isinstance(ats, list) \
                    or len(ds) != data.get("totals", {}).get("decisions") \
                    or len(ats) != data.get("totals", {}).get("attachments"):
                return _response(start_response, HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "import-count-mismatch"})
            receipt = self.workspace.record_import(actual, len(ds), len(ats), user, self.clock())
            return _response(start_response, HTTPStatus.CREATED, receipt)
        if path == "/collab/imports" and method == "GET":
            return _response(start_response, HTTPStatus.OK, {"imports": self.workspace.list_imports()})
        if path == "/collab/withdraw" and method == "POST":
            if "withdraw" not in self.decisions.permissions.get(user, frozenset()):
                return _response(start_response, HTTPStatus.FORBIDDEN, {"error": "withdraw-forbidden"})
            ctype = environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower()
            data = self.read_json(environ) if ctype == "application/json" else self.read_form(environ)
            if data is None:
                return _response(start_response, HTTPStatus.BAD_REQUEST, {"error": "invalid-submission"})
            decision_id = data.get("decisionId", "")
            reason = str(data.get("reason", "")).strip()
            withdrawal_id = str(data.get("withdrawalId", "")).strip() or ("wd-" + str(decision_id))
            expected = data.get("expectedGeneration")
            if isinstance(expected, str):
                try: expected = int(expected)
                except ValueError: expected = "invalid"
            if expected is not None and (type(expected) is not int or expected < 0):
                return _response(start_response, HTTPStatus.BAD_REQUEST, {"error": "invalid-expected-generation"})
            try:
                rec, created = self.decisions.store.withdraw(
                    self.decisions.case.project, self.decisions.case.scope, decision_id,
                    withdrawal_id=withdrawal_id, actor=user, reason=reason,
                    at=self.clock(), expected_generation=expected)
            except KeyError:
                return _response(start_response, HTTPStatus.NOT_FOUND, {"error": "unknown-decision"})
            except DecisionStaleRevision as error:
                return _response(start_response, HTTPStatus.CONFLICT,
                                 {"error": "STALE_REVISION", "expectedGeneration": error.expected,
                                  "currentGeneration": error.actual})
            except DecisionConflict as error:
                return _response(start_response, HTTPStatus.CONFLICT, {"error": "withdrawal-conflict", "detail": str(error)})
            except ValueError as error:
                return _response(start_response, HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return _response(start_response, HTTPStatus.CREATED if created else HTTPStatus.OK,
                             {"withdrawal": rec, "replayed": not created})
        if path == "/collab/attachments" and method == "GET":
            return _response(start_response, HTTPStatus.OK, {"attachments": self.workspace.list_attachments()})
        if path == "/collab/attachments" and method == "POST":
            if not self.can_write(user):
                return _response(start_response, HTTPStatus.FORBIDDEN, {"error": "write-forbidden"})
            data = self.read_json(environ)
            if data is None: return _response(start_response, HTTPStatus.BAD_REQUEST, {"error": "invalid-json"})
            ids = {e.decision_id for e in self.history()}
            if data.get("decisionId") not in ids:
                return _response(start_response, HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "unknown-decision"})
            try:
                rec = self.workspace.add_attachment(data.get("decisionId", ""), data.get("name", ""), data.get("body", ""), user, self.clock())
            except ValueError as error:
                return _response(start_response, HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return _response(start_response, HTTPStatus.CREATED, rec)
        if path.startswith("/collab/attachments/") and method == "GET":
            rec = self.workspace.get_attachment(path.rsplit("/", 1)[-1])
            if not rec: return _response(start_response, HTTPStatus.NOT_FOUND, {"error": "not-found"})
            body = rec["body"].encode("utf-8")
            start_response("200 OK", [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(body))),
                ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer")])
            return [body]
        if path == "/collab/jobs" and method == "POST":
            if not self.can_write(user):
                return _response(start_response, HTTPStatus.FORBIDDEN, {"error": "write-forbidden"})
            data = self.read_json(environ)
            if data is None: return _response(start_response, HTTPStatus.BAD_REQUEST, {"error": "invalid-json"})
            kind = data.get("kind") or "recompute-totals"
            try:
                job = self.workspace.start_job(kind, user, self.clock())
            except RuntimeError:
                return _response(start_response, HTTPStatus.TOO_MANY_REQUESTS, {"error": "too-many-active-jobs"})
            return _response(start_response, HTTPStatus.CREATED, job)
        if path.startswith("/collab/jobs/") and method == "GET":
            job = self.workspace.get_job(path.rsplit("/", 1)[-1])
            if not job: return _response(start_response, HTTPStatus.NOT_FOUND, {"error": "not-found"})
            return _response(start_response, HTTPStatus.OK, job)
        return _response(start_response, HTTPStatus.NOT_FOUND, {"error": "not-found"})

    @staticmethod
    def read_json(environ):
        try:
            n = int(environ.get("CONTENT_LENGTH", "0") or 0)
            if n <= 0 or n > 65536: return None
            data = json.loads(environ["wsgi.input"].read(n).decode("utf-8"))
            return data if isinstance(data, dict) else None
        except (ValueError, UnicodeError):
            return None

    @staticmethod
    def read_form(environ):
        try:
            n = int(environ.get("CONTENT_LENGTH", "0") or 0)
            if n <= 0 or n > 65536: return None
            parsed = parse_qs(environ["wsgi.input"].read(n).decode("utf-8"), keep_blank_values=True)
            return {k: v[0] for k, v in parsed.items() if len(v) == 1}
        except (ValueError, UnicodeError):
            return None

    def export_payload(self):
        history = self.history()
        decisions = [{"decisionId": e.decision_id, "status": e.decision.status,
                      "author": e.decision.author, "at": e.decision.at.isoformat()} for e in history]
        atts = self.workspace.list_attachments()
        totals = self.totals()
        body = {"schema": "ew05-handover-collab-export-1", "project": self.decisions.case.project,
                "revision": self.decisions.case.scope.revision, "decisions": decisions,
                "attachments": atts, "withdrawals": self.decisions.store.withdrawals(
                    self.decisions.case.project, self.decisions.case.scope), "totals": totals}
        body["contentSha256"] = sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        return body

    def totals(self):
        history = self.history()
        statuses = {}
        for e in history:
            statuses[e.decision.status] = statuses.get(e.decision.status, 0) + 1
        return {"decisions": len(history), "statuses": statuses,
                "withdrawn": len(self.decisions.store.withdrawals(self.decisions.case.project, self.decisions.case.scope)),
                "activeDecisions": len(self.decisions.store.effective_history(self.decisions.case.project, self.decisions.case.scope)),
                "attachments": len(self.workspace.list_attachments()),
                "jobs": len(self.workspace.list_jobs())}

    TEXTS = {
        "en": {"title": "Handover collaboration", "intro": "synthetic rehearsal · no product acceptance",
               "principal": "Signed-in principal", "scope": "scope", "decisions": "Decisions", "statuses": "Statuses",
               "attachments": "Attachments", "jobs": "Jobs", "search": "Search decisions", "find": "Search",
               "links": "Decision links", "matching": "matching", "entry": "Decision entry form",
               "totals": "Totals JSON", "background": "Background jobs (recent)", "language": "Language",
               "withdraw": "Withdraw", "withdrawReason": "Reason", "withdrawn": "withdrawn",
               "active": "Active decisions", "withdrawnCount": "Withdrawn", "navStandalone": "Autonomous training module · other modules are not connected",
               "themeLanguage": "Language", "theme": "Theme", "skip": "Skip to main content",
               "noDecisions": "No matching decisions.", "noAttachments": "No matching attachments.", "noJobs": "No recent jobs.",
               "noStatuses": "None", "status_accepted": "Accepted", "status_full": "Full acceptance",
               "status_conditional": "Conditional acceptance", "status_partial": "Partial acceptance"},
        "ru": {"title": "Сотрудничество Handover", "intro": "синтетическая репетиция · не продуктовая приёмка",
               "principal": "Активный участник", "scope": "область", "decisions": "Решения", "statuses": "Статусы",
               "attachments": "Вложения", "jobs": "Задачи", "search": "Поиск решений", "find": "Найти",
               "links": "Ссылки на решения", "matching": "совпадений", "entry": "Форма решения",
               "totals": "Итоги JSON", "background": "Фоновые задачи (недавние)", "language": "Язык",
               "withdraw": "Отозвать", "withdrawReason": "Причина", "withdrawn": "отозвано",
               "active": "Действующие решения", "withdrawnCount": "Отозвано", "navStandalone": "Автономный учебный модуль · другие модули не подключены",
               "themeLanguage": "Язык", "theme": "Тема", "skip": "Перейти к содержимому",
               "noDecisions": "Подходящих решений нет.", "noAttachments": "Подходящих вложений нет.", "noJobs": "Недавних задач нет.",
               "noStatuses": "Нет", "status_accepted": "Принято", "status_full": "Полная приёмка",
               "status_conditional": "Условная приёмка", "status_partial": "Частичная приёмка"},
    }

    def page(self, start_response, user, q, lang="en", theme="light"):
        T = self.TEXTS[lang]
        tparam = theme_suffix(theme)
        history = self.history()
        ql = q.lower()
        rows = [e for e in history if not ql or ql in e.decision_id.lower()
                or ql in e.decision.status.lower() or ql in (e.decision.author or "").lower()]
        atts = self.workspace.list_attachments()
        matches = [a for a in atts if not ql or ql in a["name"].lower() or ql in a["decisionId"].lower()]
        jobs = self.workspace.list_jobs()
        totals = self.totals()
        withdrawn = {w["decisionId"]: w for w in self.decisions.store.withdrawals(
            self.decisions.case.project, self.decisions.case.scope)}
        can_withdraw = "withdraw" in self.decisions.permissions.get(user, frozenset())
        links = []
        for e in rows:
            d = e.decision
            status_label = T.get("status_" + d.status, d.status)
            anchor = "decision-" + quote(e.decision_id, safe="")
            row = '<li id="' + escape(anchor) + '"><a href="/collab?lang=' + lang + tparam + (('&q=' + quote(q, safe='')) if q else '') + '#' + escape(anchor) + '">'
            row += escape(e.decision_id) + '</a> · ' + escape(status_label) + ' · '
            row += escape(d.author or '') + ' · ' + escape(d.at.isoformat())
            if e.decision_id in withdrawn:
                w = withdrawn[e.decision_id]
                row += ' · <strong>' + escape(T["withdrawn"]) + '</strong> · ' + escape(w["withdrawalId"]) + ' · ' + escape(w["reason"])
            elif can_withdraw:
                row += ('<form method="post" action="/collab/withdraw"><input type="hidden" name="decisionId" value="'
                        + escape(e.decision_id) + '"><label>' + escape(T["withdrawReason"])
                        + ' <input name="reason" required></label><button type="submit">' + escape(T["withdraw"]) + '</button></form>')
            links.append(row + '</li>')
        at_html = "".join('<li><a href="' + escape(a["link"]) + '">' + escape(a["name"]) + '</a> · '
                          + escape(a["decisionId"]) + ' · ' + str(a["bytes"]) + ' B</li>' for a in matches)
        job_html = "".join('<li>' + escape(j["id"]) + ' · ' + escape(j["status"]) + ' · '
                           + escape(j["kind"]) + '</li>' for j in jobs)
        statuses_text = ", ".join(
            f"{T.get('status_' + k, k)}: {v}" for k, v in sorted(totals["statuses"].items())
        ) or T["noStatuses"]
        qpart = ('&q=' + quote(q, safe='')) if q else ''
        switch = ('<a href="/collab?lang=en' + tparam + qpart + '">English</a> · '
                  '<a href="/collab?lang=ru' + tparam + qpart + '">Русский</a>')
        theme_nav = theme_links('/collab', lang, theme)
        header = ('<header><nav class="global-nav" aria-label="EDWall Handover"><strong>EDWall · Handover</strong> '
                  + '<a href="/collab?lang=' + lang + tparam + qpart + '" aria-current="page">' + escape(T["title"]) + '</a>'
                  + ' <a href="' + escape(self.decisions.case.path) + '/entry?lang=' + lang + tparam + '">' + escape(T["entry"]) + '</a>'
                  + ' <span class="muted">' + escape(T["navStandalone"]) + '</span></nav></header>')
        links_section = ('<ul>' + "".join(links) + '</ul>') if links else ('<p class="muted">' + escape(T["noDecisions"]) + '</p>')
        at_section = ('<ul>' + at_html + '</ul>') if at_html else ('<p class="muted">' + escape(T["noAttachments"]) + '</p>')
        job_section = ('<ul>' + job_html + '</ul>') if job_html else ('<p class="muted">' + escape(T["noJobs"]) + '</p>')
        html = ('<!doctype html><html lang="' + lang + '" data-theme="' + theme + '"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>' + escape(T["title"]) + '</title><style>' + self.tokens + AUTO_DARK_CSS
                + '*{box-sizing:border-box}body{font:15px/1.5 var(--sans);margin:0;overflow-wrap:anywhere;background:var(--paper);color:var(--ink)}'
                '.skip-link{position:absolute;left:-9999px;top:0;background:var(--accent);color:var(--on);padding:8px 12px;z-index:100}'
                '.skip-link:focus{left:12px;top:12px}'
                'a{color:var(--link)}dl{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}'
                'dl div{background:var(--wash);border:1px solid var(--line);padding:8px 12px;min-width:110px}'
                'dt{font-size:.82rem;color:var(--muted)}dd{margin:2px 0 0;font-weight:600}'
                'h1,h2{font-family:var(--serif);font-weight:400}.muted{color:var(--muted)}'
                'button,input{font:inherit;min-height:44px;padding:6px 10px;max-width:100%;background:var(--surface);color:var(--ink);border:1px solid var(--rule);border-radius:var(--radius)}'
                'button{cursor:pointer}button:hover{background:var(--wash)}'
                '.global-nav{display:flex;gap:12px;flex-wrap:wrap;align-items:center;padding:12px clamp(16px,4vw,48px);background:var(--wash);border-bottom:1px solid var(--line)}'
                '.global-nav a,.prefs a{display:inline-flex;align-items:center;min-height:36px;padding:2px 6px}'
                '.collab-main{max-width:64rem;margin:24px auto;padding:24px;background:var(--surface);border:1px solid var(--line);border-top:3px solid var(--accent)}'
                '.prefs{display:flex;gap:16px;flex-wrap:wrap;margin-bottom:12px}'
                ':focus-visible{outline:3px solid var(--focus);outline-offset:2px}'
                '@media (pointer:coarse){.global-nav a,.prefs a{min-height:44px}}'
                '@media (max-width:430px){.collab-main{margin:12px;padding:16px}.global-nav{padding:10px 12px}}'
                '@media print{:root,:root[data-theme=dark],:root[data-theme=auto]{color-scheme:light;--paper:#fff;--surface:#fff;--ink:#132c28;--muted:#3e534b;--line:#aabeb4;--rule:#476059;--wash:#edf1ec;--accent:#124f43}header,.skip-link,.prefs,form{display:none}.collab-main{margin:0;padding:0;border:0}body{background:#fff}}'
                '@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}</style></head><body>'
                '<a class="skip-link" href="#main-content">' + escape(T["skip"]) + '</a>'
                + header +
                '<main id="main-content" class="collab-main"><div class="prefs"><nav aria-label="' + escape(T["themeLanguage"]) + '">' + T["language"] + ': ' + switch + '</nav><nav aria-label="' + escape(T["theme"]) + '">' + theme_nav + '</nav></div>'
                '<h1>' + escape(T["title"]) + '</h1><p class="muted">' + escape(T["intro"]) + '</p>'
                '<p>' + escape(T["principal"]) + ': <strong>' + escape(user) + '</strong> · ' + escape(T["scope"]) + ' '
                + escape(self.decisions.case.project) + ' · ' + escape(self.decisions.case.scope.revision) + '</p>'
                '<dl><div><dt>' + escape(T["decisions"]) + '</dt><dd>' + str(totals["decisions"]) + '</dd></div>'
                '<div><dt>' + escape(T["statuses"]) + '</dt><dd>' + escape(statuses_text) + '</dd></div>'
                '<div><dt>' + escape(T["attachments"]) + '</dt><dd>' + str(totals["attachments"]) + '</dd></div>'
                '<div><dt>' + escape(T["jobs"]) + '</dt><dd>' + str(totals["jobs"]) + '</dd></div>'
                '<div><dt>' + escape(T["active"]) + '</dt><dd>' + str(totals["activeDecisions"]) + '</dd></div>'
                '<div><dt>' + escape(T["withdrawnCount"]) + '</dt><dd>' + str(totals["withdrawn"]) + '</dd></div></dl>'
                '<form method="get" action="/collab"><input type="hidden" name="lang" value="' + lang + '"><input type="hidden" name="theme" value="' + theme + '">'
                '<label>' + escape(T["search"]) + ' <input name="q" value="' + escape(q) + '"></label>'
                '<button>' + escape(T["find"]) + '</button></form>'
                '<h2>' + escape(T["links"]) + ' · ' + str(len(rows)) + ' ' + escape(T["matching"]) + '</h2>' + links_section +
                '<p><a href="' + escape(self.decisions.case.path) + '/entry?lang=' + lang + tparam + '">' + escape(T["entry"]) + '</a> · '
                '<a href="/collab/summary">' + escape(T["totals"]) + '</a></p>'
                '<h2>' + escape(T["attachments"]) + ' · ' + str(len(matches)) + ' ' + escape(T["matching"]) + '</h2>' + at_section +
                '<h2>' + escape(T["background"]) + '</h2>' + job_section + '</main></body></html>')
        return _html_response(start_response, HTTPStatus.OK, html)