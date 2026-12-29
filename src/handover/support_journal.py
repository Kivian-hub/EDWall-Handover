"""Optional local refusal history. Only predefined operation names may be recorded."""

from contextlib import closing
from datetime import datetime, timezone
from html import escape
import re
import secrets
import sqlite3
from urllib.parse import quote


STEPS = {
    "login": ("Sign in", "Вход"),
    "workspace": ("Review decisions and attachments", "Просмотр решений и вложений"),
    "decision": ("Review a decision", "Проверка решения"),
    "receive": ("Check an incoming package", "Проверка входящего комплекта"),
    "delivery": ("Review a delivery", "Проверка выдачи"),
    "transfer": ("Check a practice transfer", "Проверка учебной передачи"),
}
REASONS = {
    401: ("Sign in again.", "Войдите ещё раз."),
    403: ("Check your access with the project owner.", "Уточните права у владельца проекта."),
    409: ("Refresh the record and check the current revision.", "Обновите запись и проверьте текущую редакцию."),
    422: ("Check the source data and try again.", "Проверьте исходные данные и повторите попытку."),
    400: ("Check the submitted information.", "Проверьте введённые сведения."),
}
LABELS = (
    ("Reference", "Time", "Step", "Reason", "Review details for support", "Save a copy", "Nothing is sent."),
    ("Номер обращения", "Время", "Действие", "Причина", "Проверить сведения для поддержки",
     "Сохранить копию", "Данные никуда не отправляются."),
)


def find(path, reference):
    if not re.fullmatch(r"[0-9]{6}-[0-9]{6}-[0-9]{6}", reference) or not path.is_file():
        return None
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("SELECT * FROM refusals WHERE reference=?", (reference,)).fetchone()
        return dict(row) if row else None


def record(path, step, status, version):
    reference = "-".join(f"{secrets.randbelow(1000000):06}" for _ in range(3))
    at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    with closing(sqlite3.connect(path, timeout=0.25)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS refusals (
            reference TEXT PRIMARY KEY, at TEXT, version TEXT, step TEXT, status INTEGER)""")
        db.execute("INSERT INTO refusals VALUES (?,?,?,?,?)", (reference, at, version, step, status))
        db.execute("""DELETE FROM refusals WHERE rowid IN
                      (SELECT rowid FROM refusals ORDER BY rowid DESC LIMIT -1 OFFSET 500)""")
    return reference, at


def note(reference, at, version, step, status, lang):
    i = int(lang == "ru")
    fields = (reference, at, STEPS[step][i], REASONS[status][i])
    return "\n".join(["EDWall Handover Server " + version] +
                     [label + " · " + value for label, value in zip(LABELS[i], fields)])


def panel(text, lang):
    review, save, privacy = LABELS[int(lang == "ru")][4:]
    return (f'<details style="margin:1rem;overflow-wrap:anywhere"><summary>{review}</summary>'
            f'<pre style="white-space:pre-wrap">{escape(text)}</pre><p>{privacy}</p>'
            f'<a href="data:text/plain;charset=utf-8,{quote(text, safe="")}" '
            f'download="Handover.txt">{save}</a></details>')


def with_journal(app, path, version, decisions):
    """Wrap the local server's immediate list responses without changing API bodies."""
    def run(environ, start_response):
        target = environ.get("PATH_INFO", "")
        first = target.split("/", 2)[1] if target.startswith("/") else ""
        step = {"login":"login", "collab":"workspace", "review":"decision", "delivery":"delivery",
                "receive":"receive", "rehearsal":"transfer"}.get(first)
        if target in (decisions, decisions + "/entry"):
            step = "decision"
        if not step:
            return app(environ, start_response)
        captured = []
        body = app(environ, lambda status, headers: captured.append((status, headers)))
        status, headers = captured[0]
        code = int(status[:3])
        if code in REASONS:
            try:
                ref, at = record(path, step, code, version)
            except sqlite3.Error:
                # Failure to record a diagnostic must never change a decision or a refusal.
                headers.append(("Handover-Journal", "unavailable"))
            else:
                headers.append(("Handover-Reference", ref))
                if dict(headers).get("Content-Type", "").startswith("text/html"):
                    page = b"".join(body).decode("utf-8")
                    lang = "ru" if '<html lang="ru"' in page else "en"
                    extra = panel(note(ref, at, version, step, code, lang), lang)
                    end = "</main>" if "</main>" in page else "</body>"
                    body = [page.replace(end, extra + end, 1).encode("utf-8")]
                    headers = [(key, str(len(body[0])) if key.lower()=="content-length" else value)
                               for key, value in headers]
        start_response(status, headers)
        return body
    return run
