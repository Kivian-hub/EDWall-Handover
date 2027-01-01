"""Isolated training workspace for the EPC handover dossier."""
from base64 import b64encode
from hashlib import sha256
from html import escape
from http import HTTPStatus

from .addressed import document
from .decision_server import response
from .intake_http import ASSETS, STYLE
from .ui_theme import AUTO_DARK_CSS, PAGE_CSP, parse_preferences, theme_links


def page(start, environ, supply=False, audit_check=False, manager=None):
    lang, theme = parse_preferences(environ)
    script = (ASSETS / ("supply.js" if supply else "epc.js")).read_text(encoding="utf8")
    csp = PAGE_CSP + " 'sha256-" + b64encode(sha256(script.encode()).digest()).decode() + "'; connect-src 'self'"
    title, logout, note, reason = (("Сверка комплекта", "Выйти", "Учебная проверка сведений. Пуск и эксплуатация не разрешены.", "Основание действия")
                                   if lang == "ru" else ("Dossier review", "Sign out", "Training records only. No authority to start or operate equipment.", "Reason for action"))
    audit_form = ""
    if manager:
        title = "Доступ к передаче" if lang == "ru" else "Handover access"
        audit_form = '<section id="profiles" data-project="' + escape(manager) + '"></section>'
    if audit_check:
        audit_form = (
            '<section id="audit-preflight" aria-labelledby="audit-preflight-title">'
            '<h2 id="audit-preflight-title">' + ("Предпроверка пакета Audit" if lang == "ru" else "Audit package precheck") + '</h2>'
            '<p>' + ("Выберите один файл выгрузки Audit или два отдельных файла. Проверка ничего не импортирует." if lang == "ru"
                     else "Choose the original Audit download or the two individual files. This check imports nothing.") + '</p>'
            '<label>' + ("Выгрузка Audit" if lang == "ru" else "Audit download") + '<input type="file" id="audit-package" accept=".json,application/json"></label>'
            '<details><summary>' + ("Два отдельных файла" if lang == "ru" else "Two separate files") + '</summary>'
            '<label>' + ("Решения Audit" if lang == "ru" else "Audit decisions") + '<input type="file" id="audit-decisions" accept=".json,application/json"></label>'
            '<label>' + ("Поставка Audit" if lang == "ru" else "Audit supply") + '<input type="file" id="audit-supply" accept=".json,application/json"></label>'
            '</details><button type="button" id="audit-preflight-run">' + ("Проверить пакет" if lang == "ru" else "Check package") + '</button>'
            '<output id="audit-preflight-result" role="status"></output></section>')
    if supply and not manager:
        title = "Передача оборудования" if lang == "ru" else "Equipment handover"
    css = (ASSETS / "tokens.css").read_text(encoding="utf8") + AUTO_DARK_CSS + STYLE
    body = f"""<!doctype html><html lang="{lang}" data-theme="{theme}"><meta charset="utf-8">
<title>{title} · EDWall</title><style>{css}
main{{max-width:72rem;margin:auto}}#review{{display:block}}main>*{{min-width:0}}#body,article{{min-width:0}}#decision{{justify-content:space-between}}#decision label{{flex:1;min-width:min(16rem,100%)}}#role,nav,form{{overflow-wrap:anywhere}}nav a{{padding:.5em}}#body summary{{padding:.4rem}}html[data-interface="eims"] h1,html[data-interface="eims"] h2{{font-family:var(--sans);font-weight:650}}summary{{cursor:pointer}}table{{table-layout:fixed;border-collapse:collapse;width:100%}}th{{width:3.6em;white-space:nowrap}}td:nth-child(2){{width:24%}}details[open]{{padding-bottom:.6rem}}details p{{margin:.45rem 0}}details dl{{gap:.55rem}}
td,th{{vertical-align:top;text-align:left;padding:.45em;border-bottom:1px solid var(--line)}}button{{margin:.25rem}}
header{{display:flex;align-items:center;gap:.8rem;flex-wrap:wrap}}#role{{font-weight:bold}}
#profiles input[type=checkbox]{{width:auto}}#profiles section{{border-top:1px solid var(--line);padding:.75rem 0}}
h1{{font-size:2rem}}#notice{{color:var(--warn)}}input{{width:100%}}#body details{{overflow-wrap:anywhere}}#body .tools{{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center}}#body .tools label{{flex:1;min-width:min(18rem,100%)}}#body .entry{{border-top:1px solid var(--line);padding:.25rem 0}}#body .entry summary{{font-weight:600}}#body input, #body select{{max-width:100%;box-sizing:border-box}}#body .entry[open]{{padding:.45rem 0 1rem}}#body .entry > p{{padding-inline:.4rem}}#audit-preflight{{border:1px solid var(--line);background:var(--surface);padding:1rem;margin-top:1rem}}#audit-preflight label{{display:grid;gap:.25rem;margin:.5rem 0}}#audit-preflight output{{display:block;margin-top:.75rem;overflow-wrap:anywhere}}#audit-preflight .audit-error{{color:var(--warn)}}</style>
<nav><strong>EDWall Handover</strong><a href="?lang=en">English</a><a href="?lang=ru">Русский</a>
{theme_links('/intake', lang, theme)}
<form method="post" action="/logout"><button>{logout}</button></form></nav>
<main><header><h1>{title}</h1><span id="role"></span></header><p>{note}</p>
<output id="notice" tabindex="-1" role="status"></output>
<section id="review" hidden><div id="summary"></div><form id="decision"><label>{reason}
<input required maxlength="350" id="reason"></label><div id="actions"></div></form>
<div id="body"></div></section>{audit_form}</main><script>{script}</script></html>""".encode()
    start("200 OK", [("Content-Length", str(len(body))), ("Content-Type", "text/html; charset=utf-8"),
                     ("Cache-Control", "no-store"), ("Referrer-Policy", "same-origin"),
                     ("X-Content-Type-Options", "nosniff"), ("Content-Security-Policy", csp)])
    return [body]


class Application:
    def __init__(self, catalogue, *, supply=False):
        self.supply = supply
        self.catalogue = catalogue
        self.audit_check = bool(getattr(catalogue, "audit_preflight", None))

    def __call__(self, env, start, token, at):
        if not env.get("REMOTE_USER"):
            return response(start, HTTPStatus.UNAUTHORIZED, {"error": "LOGIN_REQUIRED"})
        try:
            if env["PATH_INFO"] == "/intake" and env["REQUEST_METHOD"] == "GET":
                if self.audit_check and env["REMOTE_USER"].endswith("-R17"):
                    code = self.catalogue.project
                    if env["REMOTE_USER"] != code+"-R17":
                        raise PermissionError
                    self.catalogue.request(token, at, {"action":"inspectProfile", "account":code+"-R13"})
                    return page(start, env, self.supply, manager=code)
                self.catalogue.request(token, at, {"action": "view"})
                return page(start, env, self.supply,
                            self.audit_check and env.get("REMOTE_USER", "").endswith("-R13"))
            if (env["PATH_INFO"] == "/intake/audit-check" and env["REQUEST_METHOD"] == "POST"
                    and env.get("CONTENT_TYPE", "").split(";")[0] == "application/json"):
                if not self.audit_check:
                    raise PermissionError
                size = int(env.get("CONTENT_LENGTH", 0))
                if not 0 < size <= 2 * 1024 * 1024:
                    raise PermissionError
                return response(start, HTTPStatus.OK,
                                self.catalogue.audit_preflight(token, at, document(env["wsgi.input"].read(size), "audit")))
            if (env["PATH_INFO"] != "/intake/action" or env["REQUEST_METHOD"] != "POST"
                    or env.get("CONTENT_TYPE", "").split(";")[0] != "application/json"):
                raise PermissionError
            size = int(env.get("CONTENT_LENGTH", 0))
            if not 0 < size <= 65536:
                raise PermissionError
            data = document(env["wsgi.input"].read(size), "action")
            return response(start, HTTPStatus.OK, self.catalogue.request(token, at, data))
        except (PermissionError, ValueError, TypeError, KeyError, OSError, RecursionError):
            return response(start, HTTPStatus.FORBIDDEN, {"error": "UNAVAILABLE"})
