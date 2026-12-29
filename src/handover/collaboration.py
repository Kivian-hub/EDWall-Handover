"""Training-only collaboration workspace for the local Handover Server rehearsal."""

from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from http import HTTPStatus
import json
from pathlib import Path
import re
import sqlite3
import threading
import time
from urllib.parse import parse_qs, quote
import uuid

from .decision_store import DecisionConflict, DecisionStaleRevision
from .ui_theme import PAGE_CSP, AUTO_DARK_CSS, case_label, display_query, parse_preferences, theme_suffix, theme_links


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
        ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "same-origin"),
        ("Content-Security-Policy", PAGE_CSP)])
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

            db.execute("""CREATE TABLE IF NOT EXISTS attempts (
                principal TEXT, token TEXT, fingerprint TEXT NOT NULL, result_id TEXT NOT NULL,
                PRIMARY KEY(principal, token))""")

    @staticmethod
    def _legacy_result(db, user, operation, content):
        """Look up unnumbered requests, including rows created before retry support."""
        if operation == "attachment":
            query = """SELECT id FROM attachments a
                       WHERE created_by=? AND decision_id=? AND name=? AND body=?
                       AND NOT EXISTS (SELECT 1 FROM attempts WHERE principal=? AND result_id=a.id)
                       LIMIT 2"""
            params = (user, *content, user)
        elif operation == "import":
            query = """SELECT id FROM imports i
                       WHERE created_by=? AND source_sha256=?
                       AND NOT EXISTS (SELECT 1 FROM attempts WHERE principal=? AND result_id=i.id)
                       LIMIT 2"""
            params = (user, content, user)
        else:
            # A calculation reads changing data. Its kind alone cannot identify a retry.
            return None
        rows = db.execute(query, params).fetchall()
        if len(rows) > 1:
            raise DecisionConflict("ambiguous-" + operation)
        return rows[0][0] if rows else None

    def _insert(self, user, operation, content, key, result_id, sql, args, *, job=False):
        """Reserve a retry and create its result in the same transaction."""
        if key is not None and not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", key):
            raise ValueError("invalid-operation-number")
        fingerprint = sha256(json.dumps([operation, content], separators=(",", ":")).encode()).hexdigest()
        reserved = False
        try:
            with closing(self._db()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                if key is None:
                    existing = self._legacy_result(db, user, operation, content)
                    if existing:
                        return existing, False
                else:
                    old = db.execute("SELECT fingerprint,result_id FROM attempts WHERE principal=? AND token=?",
                                     (user, key)).fetchone()
                    if old:
                        if old[0] != fingerprint:
                            raise DecisionConflict("operation-content-changed")
                        return old[1], False
                    db.execute("INSERT INTO attempts VALUES (?,?,?,?)", (user, key, fingerprint, result_id))
                if job:
                    reserved = self._job_slots.acquire(blocking=False)
                    if not reserved:
                        raise RuntimeError("too-many-active-jobs")
                db.execute(sql, (result_id, *args))
            return result_id, True
        except Exception:
            if reserved:
                self._job_slots.release()
            raise

    def _db(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA busy_timeout=5000")
        return db

    def add_attachment(self, decision_id, name, body, user, at, *, key=None, with_status=False):
        if not all(isinstance(v, str) and v.strip() for v in (decision_id, name, body)) or len(name) > 120:
            raise ValueError("invalid-attachment")
        aid, created = self._insert(user, "attachment", [decision_id, name, body], key,
                                    "att-" + uuid.uuid4().hex[:12], "INSERT INTO attachments VALUES (?,?,?,?,?,?)",
                                    (decision_id, name, body, user, _utc(at)))
        item = self.get_attachment(aid)
        item.update(bytes=len(item.pop("body").encode()), link="/collab/attachments/" + aid)
        return (item, created) if with_status or key is not None else item

    def list_attachments(self, decision_id=None, *, compare=False):
        with closing(self._db()) as db:
            if decision_id:
                rows = db.execute("SELECT id,decision_id,name,body,created_by,created_at FROM attachments WHERE decision_id=? ORDER BY rowid", (decision_id,)).fetchall()
            else:
                rows = db.execute("SELECT id,decision_id,name,body,created_by,created_at FROM attachments ORDER BY rowid").fetchall()
        return [{"id": r[0], "decisionId": r[1], "name": r[2], "bytes": len(r[3].encode()),
                 "createdBy": r[4], "createdAt": r[5], "link": "/collab/attachments/" + r[0],
                 **({"checksum": sha256(r[3].encode()).digest()} if compare else {})} for r in rows]

    def get_attachment(self, aid):
        with closing(self._db()) as db:
            r = db.execute("SELECT id,decision_id,name,body,created_by,created_at FROM attachments WHERE id=?", (aid,)).fetchone()
        if not r: return None
        return {"id": r[0], "decisionId": r[1], "name": r[2], "body": r[3], "createdBy": r[4], "createdAt": r[5]}

    def record_import(self, source_sha256, decisions, attachments, user, at, *, key=None, with_status=False):
        iid, created = self._insert(user, "import", source_sha256, key, "imp-" + uuid.uuid4().hex[:12],
                                    "INSERT INTO imports VALUES (?,?,?,?,?,?)",
                                    (source_sha256, decisions, attachments, user, _utc(at)))
        with closing(self._db()) as db:
            stamp, = db.execute("SELECT created_at FROM imports WHERE id=?", (iid,)).fetchone()
        item = {"id": iid, "sourceSha256": source_sha256, "decisions": decisions,
                "attachments": attachments, "createdBy": user, "createdAt": stamp}
        return (item, created) if with_status or key is not None else item

    def list_imports(self):
        with closing(self._db()) as db:
            rows = db.execute("SELECT id,source_sha256,decisions,attachments,created_by,created_at FROM imports ORDER BY rowid DESC").fetchall()
        return [{"id": r[0], "sourceSha256": r[1], "decisions": r[2], "attachments": r[3],
                 "createdBy": r[4], "createdAt": r[5]} for r in rows]

    def start_job(self, kind, user, at, *, key=None, with_status=False):
        if not isinstance(kind, str) or not 1 <= len(kind) <= 60:
            raise ValueError("invalid-job-kind")
        jid, created = self._insert(user, "job", kind, key, "job-" + uuid.uuid4().hex[:12],
                                    "INSERT INTO jobs VALUES (?,?,?,?,?,NULL,NULL)",
                                    (kind, "queued", user, _utc(at)), job=True)
        if created:
            try:
                threading.Thread(target=self._run_job, args=(jid,), daemon=True).start()
            except Exception:
                self._job_slots.release()
                with closing(self._db()) as db, db:
                    db.execute("UPDATE jobs SET status='failed' WHERE id=?", (jid,))
                raise
        item = self.get_job(jid)
        return (item, created) if with_status or key is not None else item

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
        self.documents = None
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

    def submit(self, environ, reply, operation, *args):
        key = environ.get("HTTP_IDEMPOTENCY_KEY")
        try:
            item, created = operation(*args, key=key, with_status=True)
        except DecisionConflict as exc:
            return reply(HTTPStatus.CONFLICT, {"error": str(exc)})
        except ValueError as exc:
            return reply(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except RuntimeError:
            return reply(HTTPStatus.TOO_MANY_REQUESTS, {"error": "too-many-active-jobs"})
        return reply(HTTPStatus.CREATED if created else HTTPStatus.OK, item)

    def submission_reply(self, environ, start_response, user, status, payload):
        if environ.get("HTTP_ACCEPT", "").split(",")[0].strip().lower() != "text/html":
            return _response(start_response, status, payload)
        lang, theme = parse_preferences(environ)
        messages = {
            "ambiguous-attachment": (
                "There are multiple identical attachments. Review the existing copies. No copy was added.",
                "Найдено несколько одинаковых вложений. Проверьте сохранённые копии. Новая копия не добавлена."),
            "ambiguous-import": (
                "This file has several import records. Check the import history. No record was added.",
                "Файл уже зарегистрирован несколько раз. Проверьте историю импорта. Новая запись не добавлена."),
            "operation-content-changed": (
                "This request number was used for different data. Check the saved result before starting a new request.",
                "Под этим номером уже сохранены другие данные. Проверьте результат перед новым запросом."),
            "checksum-required": ("The file has no checksum. Export it again.", "В файле нет контрольной суммы. Повторите выгрузку."),
            "checksum-mismatch": ("The file has changed since export. Check the original file.",
                                  "Файл изменился после выгрузки. Проверьте исходный файл."),
            "import-count-mismatch": ("The totals do not match the records. Check the original file.",
                                      "Итоги расходятся с числом записей. Проверьте исходный файл."),
            "invalid-operation-number": (
                "Check the request number in the sending program.",
                "Проверьте номер запроса в программе отправителя."),
            "unknown-decision": ("Decision not found. Check the project and revision.",
                                 "Решение не найдено. Проверьте проект и редакцию."),
            "invalid-attachment": ("Check the attachment contents and name. Use up to 120 characters for the name.",
                                   "Проверьте содержимое и название вложения. В названии допустимо до 120 символов."),
            "write-forbidden": ("You cannot save changes. Check your permissions.",
                                "Недостаточно прав для записи. Проверьте права доступа."),
            "project-forbidden": ("This file belongs to another project.", "Файл относится к другому проекту."),
            "STALE_REVISION": ("The revision has changed. Check the current file.",
                               "Редакция изменилась. Проверьте текущий файл."),
            "too-many-active-jobs": ("Wait for a calculation to finish before trying again.",
                                     "Дождитесь завершения одного из расчётов и повторите попытку."),
        }
        if status == HTTPStatus.OK:
            message = ("This request was already recorded. No new record was added.",
                       "Запрос уже зарегистрирован. Новая запись не добавлена.")
        elif status == HTTPStatus.CREATED:
            message = ("Request recorded.", "Запрос зарегистрирован.")
        else:
            message = messages.get(payload.get("error"), (
                "The request could not be read or verified. Check the original data.",
                "Не удалось прочитать или проверить запрос. Сверьте исходные данные."))
        return self.page(start_response, user, "", lang, theme, signed=bool(environ.get("handover.login")),
                         outcome=(status, message[lang == "ru"]))

    def __call__(self, environ, start_response):
        user = self.allowed(environ)
        if not user:
            return _response(start_response, HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        path = environ.get("PATH_INFO", "")
        method = environ.get("REQUEST_METHOD", "GET")

        def reply(status, payload):
            return self.submission_reply(environ, start_response, user, status, payload)

        if path == "/collab" and method == "GET":
            qs = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True)
            q = qs.get("q", [""])[0].strip()
            lang, theme = parse_preferences(environ)
            return self.page(start_response, user, q, lang, theme, signed=bool(environ.get("handover.login")))
        if self.documents and path in ("/collab/documents", "/collab/documents/state"):
            return self.documents.serve(environ, start_response, user, self.can_write(user))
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
                return reply(HTTPStatus.FORBIDDEN, {"error": "write-forbidden"})
            data = self.read_json(environ)
            if not isinstance(data, dict) or data.get("schema") != "ew05-handover-collab-export-1":
                return reply(HTTPStatus.BAD_REQUEST, {"error": "invalid-export-format"})
            expected_sha = data.get("contentSha256")
            if not isinstance(expected_sha, str) or not expected_sha:
                return reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "checksum-required"})
            body = {k: v for k, v in data.items() if k != "contentSha256"}
            actual = sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            if expected_sha != actual:
                return reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "checksum-mismatch"})
            ds = data.get("decisions"); ats = data.get("attachments")
            if not isinstance(data.get("totals"), dict) or not isinstance(ds, list) or not isinstance(ats, list) \
                    or len(ds) != data.get("totals", {}).get("decisions") \
                    or len(ats) != data.get("totals", {}).get("attachments"):
                return reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "import-count-mismatch"})
            if data.get("project") != self.decisions.case.project:
                return reply(HTTPStatus.FORBIDDEN, {"error": "project-forbidden"})
            if data.get("revision") != self.decisions.case.scope.revision:
                return reply(HTTPStatus.CONFLICT, {"error": "STALE_REVISION"})
            return self.submit(environ, reply, self.workspace.record_import,
                               actual, len(ds), len(ats), user, self.clock())
        if path == "/collab/imports" and method == "GET":
            return _response(start_response, HTTPStatus.OK, {"imports": self.workspace.list_imports()})
        if path == "/collab/withdraw" and method == "POST":
            def reject(status, details):
                if not environ.get("HTTP_ACCEPT", "").startswith("text/html"):
                    return _response(start_response, status, details)
                lang, theme = parse_preferences(environ)
                return self.page(start_response, user, "", lang, theme,
                                 signed=bool(environ.get("handover.login")), refusal=status)

            if "withdraw" not in self.decisions.permissions.get(user, frozenset()):
                return reject(HTTPStatus.FORBIDDEN, {"error": "withdraw-forbidden"})
            ctype = environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower()
            data = self.read_json(environ) if ctype == "application/json" else self.read_form(environ)
            if data is None:
                return reject(HTTPStatus.BAD_REQUEST, {"error": "invalid-submission"})
            decision_id = data.get("decisionId", "")
            if not all(isinstance(data.get(k, ""), str) for k in ("decisionId", "reason", "withdrawalId")):
                return reject(HTTPStatus.BAD_REQUEST, {"error": "invalid-submission"})
            reason = data.get("reason", "").strip()
            withdrawal_id = str(data.get("withdrawalId", "")).strip() or ("wd-" + str(decision_id))
            expected = data.get("expectedGeneration")
            if isinstance(expected, str):
                try: expected = int(expected)
                except ValueError: expected = "invalid"
            if expected is not None and (type(expected) is not int or expected < 0):
                return reject(HTTPStatus.BAD_REQUEST, {"error": "invalid-expected-generation"})
            try:
                rec, created = self.decisions.store.withdraw(
                    self.decisions.case.project, self.decisions.case.scope, decision_id,
                    withdrawal_id=withdrawal_id, actor=user, reason=reason,
                    at=self.clock(), expected_generation=expected)
            except KeyError:
                return reject(HTTPStatus.NOT_FOUND, {"error": "unknown-decision"})
            except DecisionStaleRevision as error:
                return reject(HTTPStatus.CONFLICT,
                                 {"error": "STALE_REVISION", "expectedGeneration": error.expected,
                                  "currentGeneration": error.actual})
            except DecisionConflict as error:
                return reject(HTTPStatus.CONFLICT, {"error": "withdrawal-conflict", "detail": str(error)})
            except ValueError as error:
                return reject(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            if ctype == "application/x-www-form-urlencoded" and environ.get("HTTP_ACCEPT", "").startswith("text/html"):
                target = "/collab" + display_query(environ) + "#decision-" + quote(decision_id, safe="")
                start_response("303 See Other", [("Location", target), ("Content-Length", "0"), ("Cache-Control", "no-store")])
                return [b""]
            return _response(start_response, HTTPStatus.CREATED if created else HTTPStatus.OK,
                             {"withdrawal": rec, "replayed": not created})
        if path == "/collab/attachments" and method == "GET":
            return _response(start_response, HTTPStatus.OK, {"attachments": self.workspace.list_attachments()})
        if path == "/collab/attachments" and method == "POST":
            if not self.can_write(user):
                return reply(HTTPStatus.FORBIDDEN, {"error": "write-forbidden"})
            data = self.read_json(environ)
            if data is None: return reply(HTTPStatus.BAD_REQUEST, {"error": "invalid-json"})
            ids = {e.decision_id for e in self.history()}
            if not isinstance(data.get("decisionId"), str) or data["decisionId"] not in ids:
                return reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "unknown-decision"})
            return self.submit(environ, reply, self.workspace.add_attachment,
                               data.get("decisionId", ""), data.get("name", ""), data.get("body", ""),
                               user, self.clock())
        if path.startswith("/collab/attachments/") and method == "GET":
            rec = self.workspace.get_attachment(path.rsplit("/", 1)[-1])
            if not rec: return _response(start_response, HTTPStatus.NOT_FOUND, {"error": "not-found"})
            body = rec["body"].encode("utf-8")
            start_response("200 OK", [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer")])
            return [body]
        if path == "/collab/jobs" and method == "POST":
            if not self.can_write(user):
                return reply(HTTPStatus.FORBIDDEN, {"error": "write-forbidden"})
            data = self.read_json(environ)
            if data is None: return reply(HTTPStatus.BAD_REQUEST, {"error": "invalid-json"})
            kind = data.get("kind", "recompute-totals")
            return self.submit(environ, reply, self.workspace.start_job, kind, user, self.clock())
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
            raw = environ["wsgi.input"].read(n)
            if len(raw) != n:
                return None
            data = json.loads(raw.decode("utf-8"))
            # Escaped surrogate code points cannot be stored in UTF-8.
            json.dumps(data, ensure_ascii=False).encode("utf-8")
            return data if isinstance(data, dict) else None
        except (ValueError, RecursionError):
            return None

    @staticmethod
    def read_form(environ):
        try:
            n = int(environ.get("CONTENT_LENGTH", "0") or 0)
            if n <= 0 or n > 65536: return None
            raw = environ["wsgi.input"].read(n)
            if len(raw) != n:
                return None
            parsed = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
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
        "en": {"title": "Handover collaboration", "intro": "Training project · Decisions apply only to the example.",
               "principal": "Signed in as", "scope": "Project", "decisions": "Decisions", "statuses": "Statuses",
               "attachments": "Attachments", "jobs": "Jobs", "search": "Search decisions", "find": "Search",
               "links": "Decision links", "matching": "Matches", "entry": "Decision entry form",
               "totals": "Download totals (JSON)", "background": "Background jobs (recent)", "language": "Language",
               "withdraw": "Withdraw", "withdrawReason": "Reason", "withdrawn": "withdrawn",
               "active": "Active decisions", "withdrawnCount": "Withdrawn", "navStandalone": "Autonomous training module · other modules are not connected",
               "themeLanguage": "Language", "theme": "Theme", "skip": "Skip to main content",
               "noDecisions": "No matching decisions.", "noAttachments": "No matching attachments.", "noJobs": "No recent jobs.",
               "noStatuses": "None", "status_accepted": "Accepted", "status_full": "Full acceptance",
               "status_conditional": "Conditional acceptance", "status_partial": "Partial acceptance"},
        "ru": {"title": "Совместная работа в Handover", "intro": "Учебный проект · Решения действуют только в этом примере.",
               "principal": "Учётная запись", "scope": "Проект", "decisions": "Решения", "statuses": "Статусы",
               "attachments": "Вложения", "jobs": "Задачи", "search": "Поиск решений", "find": "Найти",
               "links": "Ссылки на решения", "matching": "Совпадения", "entry": "Форма решения",
               "totals": "Скачать итоги (JSON)", "background": "Фоновые задачи (недавние)", "language": "Язык",
               "withdraw": "Отозвать", "withdrawReason": "Причина", "withdrawn": "отозвано",
               "active": "Действующие решения", "withdrawnCount": "Отозвано", "navStandalone": "Автономный учебный модуль · другие модули не подключены",
               "themeLanguage": "Язык", "theme": "Тема", "skip": "Перейти к содержимому",
               "noDecisions": "Подходящих решений нет.", "noAttachments": "Подходящих вложений нет.", "noJobs": "Недавних задач нет.",
               "noStatuses": "Нет", "status_accepted": "Принято", "status_full": "Полная приёмка",
               "status_conditional": "Условная приёмка", "status_partial": "Частичная приёмка"},
    }

    def page(self, start_response, user, q, lang="en", theme="light", *, signed=False, refusal=None, outcome=None):
        T = self.TEXTS[lang]
        tparam = theme_suffix(theme)
        history = self.history()
        ql = q.lower()
        rows = [e for e in history if not ql or ql in e.decision_id.lower()
                or ql in e.decision.status.lower() or ql in (e.decision.author or "").lower()]
        atts = self.workspace.list_attachments(compare=True)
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
                row += ' · <strong>' + escape(T["withdrawn"]) + '</strong> · ' + escape(w["reason"])
            elif can_withdraw:
                row += ('<form method="post" action="/collab/withdraw?lang=' + lang + tparam + '"><input type="hidden" name="decisionId" value="'
                        + escape(e.decision_id) + '"><input type="hidden" name="expectedGeneration" value="'
                        + str(len(history) + len(withdrawn)) + '"><label>' + escape(T["withdrawReason"])
                        + ' <input name="reason" required></label><button type="submit">' + escape(T["withdraw"]) + '</button></form>')
            links.append(row + '</li>')
        ru = lang == "ru"
        documents = ('<p><a href="/collab/documents?lang=' + lang + tparam + '">' +
                     ("Связи с документами" if ru else "Document links") + '</a></p>') if self.documents else ""
        by_name = Counter((a["decisionId"], a["name"]) for a in matches)
        by_content = Counter((a["decisionId"], a["name"], a["checksum"]) for a in matches)
        sequence = Counter()
        at_rows = []
        for a in matches:
            identity = a["decisionId"], a["name"]
            sequence[identity] += 1
            label = ""
            if by_name[identity] > 1:
                label = (f" · Файл с таким именем {sequence[identity]} из {by_name[identity]}" if ru else
                         f" · File with this name {sequence[identity]} of {by_name[identity]}")
                if by_content[(*identity, a["checksum"])] > 1:
                    label += " · Есть точная копия" if ru else " · Identical copy found"
                else:
                    label += " · Содержимое отличается" if ru else " · Different contents"
            at_rows.append('<li><a href="' + escape(a["link"]) + '">' + escape(a["name"]) + '</a> · '
                           + escape(a["decisionId"]) + ' · ' + str(a["bytes"]) + (" Б" if ru else " B")
                           + label + ' · ' + escape(a["createdBy"]) + '</li>')
        at_html = "".join(at_rows)
        imports = self.workspace.list_imports()
        import_section = ""
        if imports:
            title = "История импорта" if ru else "Import history"
            import_section = '<h2>' + title + '</h2><ol>' + "".join(
                '<li>' + escape(row["createdAt"]) + ' · ' + escape(row["createdBy"]) + ' · '
                + T["decisions"] + ' · ' + str(row["decisions"]) + ' · ' + T["attachments"] + ' · '
                + str(row["attachments"]) + '</li>' for row in imports) + '</ol>'
        states = {"queued": ("Queued", "В очереди"), "running": ("Running", "Выполняется"),
                  "complete": ("Complete", "Завершено"), "failed": ("Failed", "Ошибка")}
        job_html = "".join('<li>' + ("Пересчёт итогов" if lang == "ru" else "Recalculate totals") + ' · '
                           + states.get(j["status"], ("Unknown", "Неизвестно"))[lang == "ru"] + '</li>' for j in jobs)
        statuses_text = ", ".join(
            f"{T.get('status_' + k, k)}: {v}" for k, v in sorted(totals["statuses"].items())
        ) or T["noStatuses"]
        qpart = ('&q=' + quote(q, safe='')) if q else ''
        switch = ('<a href="/collab?lang=en' + tparam + qpart + '">English</a> · '
                  '<a href="/collab?lang=ru' + tparam + qpart + '">Русский</a>')
        theme_nav = theme_links('/collab', lang, theme, suffix=qpart)
        header = ('<header><nav class="global-nav" aria-label="EDWall Handover"><strong>EDWall · Handover</strong> '
                  + '<a href="/collab?lang=' + lang + tparam + qpart + '" aria-current="page">' + escape(T["title"]) + '</a>'
                  + ' <a href="/review?lang=' + lang + tparam + '">' + escape(T["entry"]) + '</a>'
                  + ' <span class="muted">' + escape(T["navStandalone"]) + '</span></nav></header>')
        if signed:
            label = "Выйти" if lang == "ru" else "Sign out"
            signout = (f'<form action="/logout?lang={lang}{tparam}" method="post">'
                       f'<button type="submit">{label}</button></form>')
            header = header.replace("</nav>", signout + "</nav>")
        notice = ""
        if outcome:
            status, message = outcome
            role = "alert" if status >= 400 else "status"
            notice = f'<p role="{role}">{escape(message)}</p>'
        if refusal is not None:
            labels = {
                403: ("You cannot withdraw this decision. Check your permissions.",
                      "Недостаточно прав для отзыва решения. Проверьте права доступа."),
                409: ("The decision changed. Review its current status before trying again.",
                      "Решение изменилось. Проверьте его состояние перед новой попыткой."),
                404: ("Decision not found. Check the project and revision.",
                      "Решение не найдено. Проверьте проект и редакцию."),
            }
            text = labels.get(refusal, ("Enter a reason and review the selected decision.",
                                        "Укажите причину отзыва и проверьте выбранное решение."))[lang == "ru"]
            notice = f'<p role="alert">{text}</p>'
        links_section = ('<ul>' + "".join(links) + '</ul>') if links else ('<p class="muted">' + escape(T["noDecisions"]) + '</p>')
        at_section = ('<ul>' + at_html + '</ul>') if at_html else ('<p class="muted">' + escape(T["noAttachments"]) + '</p>')
        job_section = ('<ul>' + job_html + '</ul>') if job_html else ('<p class="muted">' + escape(T["noJobs"]) + '</p>')
        html = ('<!doctype html><html lang="' + lang + '" data-theme="' + theme + '"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>' + escape(T["title"]) + '</title><style>' + self.tokens + AUTO_DARK_CSS
                + '*{box-sizing:border-box}body{font:15px/1.5 var(--sans);margin:0;overflow-wrap:anywhere;background:var(--paper);color:var(--ink)}'
                '.skip-link{position:absolute;left:-9999px;top:0;background:var(--accent);color:var(--on);padding:8px 12px;z-index:100}'
                '.skip-link:focus{left:12px;top:12px}'
                '[role=alert],[role=status]{padding:.75rem;border-left:4px solid currentColor;background:var(--wash)}'
                '[role=alert]{color:var(--bad);background:var(--badbg)}'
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
                '<h1>' + escape(T["title"]) + '</h1>' + notice + '<p class="muted">' + escape(T["intro"]) + '</p>'
                '<p>' + escape(T["principal"]) + ': <strong>' + escape(user) + '</strong> · '
                + escape(case_label(self.decisions.case, lang)) + '</p>' + documents +
                '<dl><div><dt>' + escape(T["decisions"]) + '</dt><dd>' + str(totals["decisions"]) + '</dd></div>'
                '<div><dt>' + escape(T["statuses"]) + '</dt><dd>' + escape(statuses_text) + '</dd></div>'
                '<div><dt>' + escape(T["attachments"]) + '</dt><dd>' + str(totals["attachments"]) + '</dd></div>'
                '<div><dt>' + escape(T["jobs"]) + '</dt><dd>' + str(totals["jobs"]) + '</dd></div>'
                '<div><dt>' + escape(T["active"]) + '</dt><dd>' + str(totals["activeDecisions"]) + '</dd></div>'
                '<div><dt>' + escape(T["withdrawnCount"]) + '</dt><dd>' + str(totals["withdrawn"]) + '</dd></div></dl>'
                '<form method="get" action="/collab"><input type="hidden" name="ui" value="">'
                '<input type="hidden" name="lang" value="' + lang + '"><input type="hidden" name="theme" value="' + theme + '">'
                '<label>' + escape(T["search"]) + ' <input name="q" value="' + escape(q) + '"></label>'
                '<button>' + escape(T["find"]) + '</button></form>'
                '<h2>' + escape(T["links"]) + ' · ' + escape(T["matching"]) + ' · ' + str(len(rows)) + '</h2>' + links_section +
                '<p><a href="/review?lang=' + lang + tparam + '">' + escape(T["entry"]) + '</a> · '
                '<a href="/collab/summary" download="Handover.json">' + escape(T["totals"]) + '</a></p>'
                '<h2>' + escape(T["attachments"]) + ' · ' + escape(T["matching"]) + ' · ' + str(len(matches)) + '</h2>' + at_section +
                '<h2>' + escape(T["background"]) + '</h2>' + job_section + import_section + '</main></body></html>')
        return _html_response(start_response, outcome[0] if outcome else refusal or HTTPStatus.OK, html)
