"""Local Server form backed by the existing decision route and trusted host identity."""

from html import escape
from http import HTTPStatus
from io import BytesIO
import json
from pathlib import Path
from urllib.parse import parse_qs

from .ui_theme import PAGE_CSP, AUTO_DARK_CSS, THEME_LABELS, case_label, parse_preferences, theme_suffix, theme_links


def exception_text(reason, language):
    if language == "ru" and reason == "Temporary exception for an open synthetic observation.":
        return "Временное исключение для открытого замечания в учебном проекте."
    return escape(reason)


TEXT = {
    "en": {
        "title": "Handover decisions", "id": "Decision ID", "submit": "Record decision", "reset": "Reset / Clear form",
        "action": "Decision type", "proposal": "Proposed exception", "choose": "Choose a decision",
        "full": "Full acceptance", "conditional": "Conditional acceptance",
        "history": "Decision history", "empty": "No decisions recorded.",
        "accepted": "Accepted", "created": "Decision recorded.",
        "replayed": "Existing decision returned.", "review": "Review required",
        "forbidden": "You do not have permission for this operation.",
        "authentication-required": "Authentication required.",
        "exception-approval-forbidden": "You cannot approve this exception.",
        "invalid-submission": "Check the decision ID and action.",
        "decision-id-conflict": "This ID is already assigned to a different decision.",
        "STALE_REVISION": "The decision history changed. Review the current entries before submitting again.",
        "decision-withdrawn": "This decision was withdrawn. Review the history before recording a new decision.",
        "withdrawn": "Withdrawn",
        "decision-blocked": "The decision is blocked by the current conditions.",
        "invalid-origin": "The form must be submitted from its original page.",
        "navCollab": "Collaboration workspace", "navEntry": "Decision form", "navStandalone": "Autonomous training module · other modules are not connected",
        "themeLanguage": "Language", "skip": "Skip to main content",
    },
    "ru": {
        "title": "Решения Handover", "id": "ID решения", "submit": "Записать решение", "reset": "Очистить форму",
        "action": "Вид решения", "proposal": "Предложенное исключение", "choose": "Выберите решение",
        "full": "Полная приёмка", "conditional": "Условная приёмка",
        "history": "История решений", "empty": "Решений пока нет.",
        "accepted": "Принято", "created": "Решение записано.",
        "replayed": "Возвращено сохранённое решение.", "review": "Требуется пересмотр",
        "forbidden": "Нет полномочий на эту операцию.",
        "authentication-required": "Требуется вход.",
        "exception-approval-forbidden": "У вас нет права утвердить это исключение.",
        "invalid-submission": "Проверьте ID решения и действие.",
        "decision-id-conflict": "Этот ID уже присвоен другому решению.",
        "STALE_REVISION": "История решений изменилась. Перед повторной отправкой проверьте текущие записи.",
        "decision-withdrawn": "Решение отозвано. Проверьте историю перед записью нового решения.",
        "withdrawn": "Отозвано",
        "decision-blocked": "Текущие условия блокируют решение.",
        "invalid-origin": "Отправьте форму с исходной страницы.",
        "navCollab": "Совместная работа", "navEntry": "Форма решения", "navStandalone": "Учебный режим · другие модули не подключены",
        "themeLanguage": "Язык", "skip": "Перейти к содержимому",
    },
}


def request_fields(environ):
    size = int(environ.get("CONTENT_LENGTH", "0") or "0")
    if not 0 < size <= 4096:
        raise ValueError("Invalid form length.")
    raw = environ["wsgi.input"].read(size)
    if len(raw) != size:
        raise ValueError("Incomplete form.")
    fields = parse_qs(raw.decode("ascii"), keep_blank_values=True, strict_parsing=True,
                      errors="strict", max_num_fields=3)
    if (fields.keys() not in ({"decisionId", "action"}, {"decisionId", "action", "expectedGeneration"})
            or any(len(values) != 1 for values in fields.values())):
        raise ValueError("Invalid form fields.")
    if "expectedGeneration" in fields:
        version = fields["expectedGeneration"][0]
        if not version.isascii() or not version.isdecimal():
            raise ValueError("Invalid decision history version.")
        fields["expectedGeneration"] = [int(version)]
    return {name: values[0] for name, values in fields.items()}


class DecisionEntry:
    def __init__(self, server, *, origin):
        self.server = server
        self.origin = origin
        self.path = server.case.path + "/entry"
        self.review = "/review"
        self.tokens = (Path(__file__).with_name("portable") / "tokens.css").read_text(encoding="utf-8")

    def api(self, environ, method, fields=None):
        request = {**environ, "REQUEST_METHOD": method, "PATH_INFO": self.server.case.path}
        if fields is not None:
            raw = json.dumps(fields).encode()
            request.update({"CONTENT_LENGTH": str(len(raw)), "wsgi.input": BytesIO(raw)})
        statuses = []
        body = self.server(request, lambda status, _headers: statuses.append(status))
        return HTTPStatus(int(statuses[0].split()[0])), json.loads(b"".join(body))

    def __call__(self, environ, start_response):
        if environ.get("PATH_INFO") == self.review and environ.get("REQUEST_METHOD") != "GET":
            start_response("405 Method Not Allowed", [("Allow", "GET"), ("Content-Length", "0")])
            return [b""]
        if environ.get("PATH_INFO") not in (self.path, self.review):
            return self.server(environ, start_response)

        language, theme = parse_preferences(environ)
        method = environ.get("REQUEST_METHOD")
        status, history = self.api(environ, "GET")
        if status != HTTPStatus.OK:
            return self.reply(start_response, status, language, message=history["error"], theme=theme)
        if method == "GET":
            return self.reply(start_response, status, language, environ, history, theme=theme)
        if method != "POST":
            start_response("405 Method Not Allowed", [("Allow", "GET, POST"), ("Content-Length", "0")])
            return [b""]
        if environ.get("HTTP_ORIGIN") != self.origin:
            return self.reply(start_response, HTTPStatus.FORBIDDEN, language, message="invalid-origin", theme=theme)
        try:
            fields = request_fields(environ)
        except ValueError:
            return self.reply(start_response, HTTPStatus.BAD_REQUEST, language, environ, history,
                              "invalid-submission", theme=theme)
        status, result = self.api(environ, "POST", fields)
        if status not in (HTTPStatus.CREATED, HTTPStatus.OK):
            return self.reply(start_response, status, language, environ, history, result["error"],
                              fields["decisionId"], fields["action"], theme=theme)
        # Read again through Server so an intervening permission change cannot expose the new entry.
        history_status, history = self.api(environ, "GET")
        if history_status != HTTPStatus.OK:
            return self.reply(start_response, history_status, language, message=history["error"], theme=theme)
        return self.reply(start_response, status, language, environ, history,
                          "replayed" if result["replayed"] else "created",
                          fields["decisionId"], fields["action"], theme=theme)

    def reply(self, start_response, status, language, environ=None, history=None,
              message="", decision_id="", action="", theme="light"):
        labels = TEXT[language]
        path = escape(self.review)
        tparam = theme_suffix(theme)
        content = ""
        if history is not None:
            operations = self.server.allowed_actions(environ["REMOTE_USER"])
            if operations:
                options = "".join(
                    f'<option value="{value}"{" selected" if value == action else ""}>{labels[value]}</option>'
                    for value in operations
                )
                content += (
                    f'<form method="post" action="{escape(self.path)}?lang={language}{tparam}">'
                    f'<input type="hidden" name="expectedGeneration" value="{history["generation"]}">'
                    f'<label>{labels["id"]}<input name="decisionId" value="{escape(decision_id)}" '
                    f'maxlength="128" required></label><label>{labels["action"]}<select name="action" required>'
                    f'<option value="" disabled{"" if action in operations else " selected"}>{labels["choose"]}</option>'
                    f'{options}</select></label><button>{labels["submit"]}</button> <button type="reset">{labels["reset"]}</button></form>'
                )
                if "conditional" in operations:
                    proposal = self.server.case.proposal
                    policy = escape(proposal.policy_id)
                    if proposal.policy_id == "SERVER-DEMO":
                        policy = "Учебное исключение" if language == "ru" else "Training exception"
                    content += (
                        f'<h2>{labels["proposal"]}</h2><p>{exception_text(proposal.reason, language)}</p>'
                        f'<p>{policy} · {"Автор" if language == "ru" else "Author"}: {escape(proposal.author)} · '
                        f'{escape(proposal.starts_at.isoformat())} — {escape(proposal.expires_at.isoformat())}</p>'
                    )
            content += f'<h2>{labels["history"]}</h2>'
            rows = []
            for entry in history["history"]:
                review = labels["review"] if entry["decisionId"] in history["reviewRequired"] else ""
                review_html = f'<p class="stamp">{review}</p>' if review else ""
                grant = entry["exception"]
                basis = (f'<p>{exception_text(grant["reason"], language)} · {escape(grant["expires"])}</p>' if grant else "")
                kind = labels.get(entry["status"], escape(entry["status"]))
                if entry.get("withdrawn"):
                    kind = labels["withdrawn"] + " · " + escape(entry["withdrawn"]["reason"])
                rows.append(f'<li>{escape(entry["decisionId"])} · {kind} · {escape(entry["author"] or "")}'
                            f' · {escape(entry["at"])}{review_html}{basis}</li>')
            content += "<ul>" + "".join(rows) + "</ul>" if rows else f'<p>{labels["empty"]}</p>'

        notice = f'<p role="status">{labels.get(message, labels["invalid-submission"])}</p>' if message else ""
        case = self.server.case
        context = f'<p>{escape(case_label(case, language))}</p>' if history is not None else ""
        theme_nav = theme_links(path, language, theme)
        language_nav = ('<a href="' + path + '?lang=en' + tparam + '" lang="en">English</a> · '
                        '<a href="' + path + '?lang=ru' + tparam + '" lang="ru">Русский</a>')
        header = ('<header><nav class="global-nav" aria-label="EDWall Handover"><strong>EDWall · Handover</strong> '
                  + '<a href="/collab?lang=' + language + tparam + '">' + escape(labels["navCollab"]) + '</a>'
                  + ' <a href="' + path + '?lang=' + language + tparam + '" aria-current="page">' + escape(labels["navEntry"]) + '</a>'
                  + ' <span class="muted">' + escape(labels["navStandalone"]) + '</span></nav></header>')
        body = (
            f'<!doctype html><html lang="{language}" data-theme="{theme}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{labels["title"]}</title><style>{self.tokens}{AUTO_DARK_CSS}'
            '*{box-sizing:border-box}body{background:var(--paper);color:var(--ink);font:15px/1.5 var(--sans);margin:0}'
            '.skip-link{position:absolute;left:-9999px;top:0;background:var(--accent);color:var(--on);padding:8px 12px;z-index:100}'
            '.skip-link:focus{left:12px;top:12px}'
            'main{max-width:56rem;margin:24px auto;padding:24px;background:var(--surface);border:1px solid var(--line);border-top:3px solid var(--accent)}'
            'h1,h2{font-family:var(--serif);font-weight:400}'
            'form{display:flex;gap:.75rem;flex-wrap:wrap;align-items:end}'
            'label{display:grid;gap:4px;color:var(--muted)}'
            'input,select,button{font:inherit;min-height:44px;padding:6px 10px;max-width:100%;background:var(--surface);color:var(--ink);border:1px solid var(--rule);border-radius:var(--radius)}'
            'button{cursor:pointer}button:hover{background:var(--wash)}'
            'body,li,dd,p{overflow-wrap:anywhere}a{color:var(--link)}'
            '.global-nav{display:flex;gap:12px;flex-wrap:wrap;align-items:center;padding:12px clamp(16px,4vw,48px);background:var(--wash);border-bottom:1px solid var(--line)}'
            '.global-nav a,.prefs a{display:inline-flex;align-items:center;min-height:36px;padding:2px 6px}'
            '.stamp{display:inline-block;border:1px solid var(--active);color:var(--active);padding:2px 8px;font-size:.82rem;font-weight:600}'
            '.muted{color:var(--muted)}.prefs{display:flex;gap:16px;flex-wrap:wrap;margin-bottom:12px}'
            ':focus-visible{outline:3px solid var(--focus);outline-offset:2px}'
            '@media (pointer:coarse){.global-nav a,.prefs a{min-height:44px}}'
            '@media (max-width:430px){main{margin:12px;padding:16px}.global-nav{padding:10px 12px}}'
            '@media print{:root,:root[data-theme=dark],:root[data-theme=auto]{color-scheme:light;--paper:#fff;--surface:#fff;--ink:#132c28;--muted:#3e534b;--line:#aabeb4;--rule:#476059;--wash:#edf1ec;--accent:#124f43;--active:#8a3118}header,.skip-link,.prefs,form{display:none}main{margin:0;padding:0;border:0}body{background:#fff}}'
            '@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}</style></head><body>'
            f'<a class="skip-link" href="#main-content">{escape(labels["skip"])}</a>'
            + header +
            f'<main id="main-content"><div class="prefs"><nav aria-label="{escape(labels["themeLanguage"])}">{language_nav}</nav><nav aria-label="{escape(THEME_LABELS[language]["label"])}">{theme_nav}</nav></div>'
            f'<h1>{labels["title"]}</h1>{context}{notice}{content}</main></body></html>'
        ).encode("utf-8")
        start_response(f"{status.value} {status.phrase}", [
            ("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
            ("Content-Security-Policy", PAGE_CSP),
        ])
        return [body]
