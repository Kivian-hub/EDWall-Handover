"""Local Server form backed by the existing decision route and trusted host identity."""

from html import escape
from http import HTTPStatus
from io import BytesIO
import json
from pathlib import Path
from urllib.parse import parse_qs

from .ui_theme import AUTO_DARK_CSS, parse_preferences, theme_suffix, theme_links


TEXT = {
    "en": {
        "title": "Handover decisions", "id": "Decision ID", "submit": "Record decision", "reset": "Reset / Clear form",
        "action": "Decision type", "proposal": "Proposed exception",
        "full": "Full acceptance", "conditional": "Conditional acceptance",
        "history": "Decision history", "empty": "No decisions recorded.",
        "accepted": "Accepted", "created": "Decision recorded.",
        "replayed": "Existing decision returned.", "review": "Review required",
        "forbidden": "You do not have permission for this operation.",
        "authentication-required": "Authentication required.",
        "exception-approval-forbidden": "You cannot approve this exception.",
        "invalid-submission": "Check the decision ID and action.",
        "decision-id-conflict": "This ID is already assigned to a different decision.",
        "decision-blocked": "The decision is blocked by the current conditions.",
        "invalid-origin": "The form must be submitted from its original page.",
        "navCollab": "Collaboration workspace", "navEntry": "Decision form", "navStandalone": "Autonomous training module · other modules are not connected",
        "themeLanguage": "Language",
    },
    "ru": {
        "title": "Решения Handover", "id": "ID решения", "submit": "Записать решение", "reset": "Очистить форму",
        "action": "Вид решения", "proposal": "Предложенное исключение",
        "full": "Полная приёмка", "conditional": "Условная приёмка",
        "history": "История решений", "empty": "Решений пока нет.",
        "accepted": "Принято", "created": "Решение записано.",
        "replayed": "Возвращено сохранённое решение.", "review": "Требуется пересмотр",
        "forbidden": "Нет полномочий на эту операцию.",
        "authentication-required": "Требуется вход.",
        "exception-approval-forbidden": "У вас нет права утвердить это исключение.",
        "invalid-submission": "Проверьте ID решения и действие.",
        "decision-id-conflict": "Этот ID уже присвоен другому решению.",
        "decision-blocked": "Текущие условия блокируют решение.",
        "invalid-origin": "Отправьте форму с исходной страницы.",
        "navCollab": "Рабочее место сотрудничества", "navEntry": "Форма решения", "navStandalone": "Автономный учебный модуль · другие модули не подключены",
        "themeLanguage": "Язык",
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
                      errors="strict", max_num_fields=2)
    if fields.keys() != {"decisionId", "action"} or any(len(values) != 1 for values in fields.values()):
        raise ValueError("Invalid form fields.")
    return {name: values[0] for name, values in fields.items()}


class DecisionEntry:
    def __init__(self, server, *, origin):
        self.server = server
        self.origin = origin
        self.path = server.case.path + "/entry"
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
        if environ.get("PATH_INFO") != self.path:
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
              message="", decision_id="", action="", theme="auto"):
        labels = TEXT[language]
        path = escape(self.path)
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
                    f'<form method="post" action="{path}?lang={language}{tparam}">'
                    f'<label>{labels["id"]}<input name="decisionId" value="{escape(decision_id)}" '
                    f'maxlength="128" required></label><label>{labels["action"]}<select name="action">'
                    f'{options}</select></label><button>{labels["submit"]}</button> <button type="reset">{labels["reset"]}</button></form>'
                )
                if "conditional" in operations:
                    proposal = self.server.case.proposal
                    content += (
                        f'<h2>{labels["proposal"]}</h2><p>{escape(proposal.reason)}</p>'
                        f'<p>{escape(proposal.policy_id)} · {escape(proposal.author)} · '
                        f'{escape(proposal.starts_at.isoformat())} — {escape(proposal.expires_at.isoformat())}</p>'
                    )
            content += f'<h2>{labels["history"]}</h2>'
            rows = []
            for entry in history["history"]:
                review = labels["review"] if entry["decisionId"] in history["reviewRequired"] else ""
                grant = entry["exception"]
                basis = (f'<p>{escape(grant["reason"])} · {escape(grant["expires"])}</p>' if grant else "")
                kind = labels.get(entry["status"], escape(entry["status"]))
                rows.append(f'<li>{escape(entry["decisionId"])} · {kind} · {escape(entry["author"] or "")}'
                            f' · {escape(entry["at"])}<p>{review}</p>{basis}</li>')
            content += "<ul>" + "".join(rows) + "</ul>" if rows else f'<p>{labels["empty"]}</p>'

        notice = f'<p role="status">{labels.get(message, escape(message))}</p>' if message else ""
        case = self.server.case
        context = (f'<p>{escape(case.project)} · {escape(case.scope.case_id)} · '
                   f'{escape(case.scope.revision)} · {escape(case.scope.rule_version)}</p>'
                   if history is not None else "")
        theme_nav = theme_links(path, language, theme)
        language_nav = ('<a href="' + path + '?lang=en' + tparam + '" lang="en">English</a> · '
                        '<a href="' + path + '?lang=ru' + tparam + '" lang="ru">Русский</a>')
        global_nav = ('<nav class="global-nav" aria-label="EDWall Handover"><strong>EDWall · Handover</strong> '
                      + '<a href="/collab?lang=' + language + tparam + '">' + escape(labels["navCollab"]) + '</a>'
                      + ' <a href="' + path + '?lang=' + language + tparam + '" aria-current="page">' + escape(labels["navEntry"]) + '</a>'
                      + ' <span class="muted">' + escape(labels["navStandalone"]) + '</span></nav>')
        body = (
            f'<!doctype html><html lang="{language}" data-theme="{theme}"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{labels["title"]}</title><style>{self.tokens}{AUTO_DARK_CSS}'
            'body{background:var(--paper);color:var(--ink);font:16px/1.5 var(--sans);margin:0}'
            'main{max-width:56rem;margin:auto;padding:1.5rem}form{display:flex;gap:.75rem;flex-wrap:wrap;align-items:end}'
            'label{display:grid}input,select,button{font:inherit;min-height:44px;max-width:100%}'
            'body,li,dd,p{overflow-wrap:anywhere}input,select{max-width:100%}a{color:var(--link)}'
            '.global-nav{display:flex;gap:12px;flex-wrap:wrap;align-items:center;padding:12px 24px;background:var(--wash);border-bottom:1px solid var(--line)}'
            '.muted{color:var(--muted)}.prefs{display:flex;gap:16px;flex-wrap:wrap;margin-top:12px}'
            ':focus-visible{outline:3px solid var(--focus);outline-offset:2px}</style>'
            + global_nav +
            f'<main><div class="prefs"><nav aria-label="{escape(labels["themeLanguage"])}">{language_nav}</nav><nav aria-label="{escape(theme_nav.split(":",1)[0])}">{theme_nav}</nav></div>'
            f'<h1>{labels["title"]}</h1>{context}{notice}{content}</main></html>'
        ).encode("utf-8")
        start_response(f"{status.value} {status.phrase}", [
            ("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
            ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"),
        ])
        return [body]