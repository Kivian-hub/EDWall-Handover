"""Isolated loopback workspace for a single operator-configured project."""
import base64
from hashlib import sha256
from html import escape
from http import HTTPStatus
import json
from pathlib import Path

from .decision_server import response
from .intake import unique_members, reject_constant
from .ui_theme import AUTO_DARK_CSS, PAGE_CSP, parse_preferences, theme_links


ROLE_NAMES = {
    "R01": ("Designer", "Проектировщик"),
    "R02": ("Standards reviewer", "Нормоконтролёр"),
    "R03": ("Information management specialist", "Эксперт по управлению данными"),
    "R04": ("3D specialist", "Эксперт по 3D"),
    "R05": ("Information manager", "Менеджер по управлению данными"),
    "R06": ("Lead engineer", "Ведущий инженер"),
    "R07": ("Reference data administrator", "Администратор справочников"),
    "R08": ("Project manager", "Руководитель проекта"),
    "R09": ("Procurement specialist", "Специалист по закупкам"),
    "R10": ("Equipment supplier", "Поставщик оборудования"),
    "R11": ("Design contractor", "Проектный подрядчик"),
    "R12": ("Construction specialist", "Специалист строительства"),
    "R13": ("Handover coordinator", "Координатор передачи"),
    "R14": ("Customer representative", "Представитель заказчика"),
    "R15": ("Asset owner", "Владелец активов"),
    "R16": ("Contract manager", "Менеджер договоров"),
    "R17": ("System administrator", "Системный администратор"),
    "R18": ("Warehouse and logistics", "Склад и логистика"),
    "R19": ("Construction contractor", "Подрядчик по строительно-монтажным работам"),
    "R20": ("Construction inspector", "Строительный контроль"),
    "R21": ("Design supervisor", "Авторский надзор"),
    "R22": ("Commissioning lead", "Руководитель пусконаладочных работ"),
    "R23": ("Document controller", "Специалист по документообороту"),
    "R24": ("Technical client", "Технический заказчик"),
}
ASSETS = Path(__file__).with_name("portable")
LABELS = {
    "en": ("Assigned records", "Search permitted fields", "Download selection", "Sign out",
           "Access unavailable. Sign in again or check your assignment.", "Sign in",
           "Record", "Reason", "Verify", "Authorize intake", "Attachment", "Correspondence",
           "No matching records", "Intake decision recorded", "Assignment", "Assignment version",
           "Approve access", "Apply access", "Revoke access", "Assignment updated"),
    "ru": ("Доступные записи", "Поиск в доступных полях", "Скачать выборку", "Выйти",
           "Нет доступа. Войдите снова или проверьте назначение.", "Войти",
           "Запись", "Основание", "Проверить", "Разрешить приём", "Вложение", "Переписка",
           "Нет подходящих записей", "Решение о приёме сохранено", "Назначение", "Версия назначения",
           "Согласовать доступ", "Применить доступ", "Отозвать доступ", "Назначение обновлено"),
}
FIELD_LABELS = {
    "en": {"id": "Identifier", "revision": "Revision", "status": "Status", "asOf": "As of",
           "issued": "Issued", "source": "Source", "equipment": "Equipment", "tag": "Tag",
           "order": "Order", "document": "Document", "fragment": "Excerpt", "page": "Page",
           "accepted": "Accepted", "returned": "Returned", "draft": "Draft", "review": "Under review",
           "approved": "Approved", "attachmentSha256": "Selection SHA-256", "total": "Presented"},
    "ru": {"id": "Идентификатор", "revision": "Редакция", "status": "Состояние", "asOf": "Дата среза",
           "issued": "Выдано", "source": "Источник", "equipment": "Изделие", "tag": "Тег",
           "order": "Заказ", "document": "Документ", "fragment": "Фрагмент", "page": "Страница",
           "accepted": "Принято", "returned": "Возвращено", "draft": "Черновик", "review": "На проверке",
           "approved": "Согласовано", "attachmentSha256": "SHA-256 выборки", "total": "Предъявлено"},
}
STYLE = """
*{box-sizing:border-box}body{background:var(--paper);color:var(--ink);margin:0;font:16px/1.5 var(--sans)}
nav,section,header,form{display:flex;flex-wrap:wrap;gap:12px;align-items:center}
nav,main{padding:18px 4vw}nav{border-bottom:1px solid var(--line);background:var(--wash)}
h1,h2{font-family:var(--serif);font-weight:500;line-height:1.2}h1{margin-right:auto}
a{color:var(--link)}label{display:grid;gap:4px}input,button,select{font:inherit;padding:8px;min-height:44px;
max-width:100%;color:var(--ink);background:var(--surface);border:1px solid var(--rule);border-radius:var(--radius)}
button{background:var(--accent);color:var(--on);cursor:pointer}button:disabled{opacity:.6;cursor:default}
article{margin:1em 0;background:var(--surface);border:1px solid var(--line);border-top:3px solid var(--accent);
padding:1.1rem;overflow-wrap:anywhere;border-radius:var(--radius)}dt{font-weight:600;color:var(--muted)}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr));gap:1rem}dd{margin:0}
:focus-visible{outline:3px solid var(--focus);outline-offset:3px}pre{white-space:pre-wrap;overflow-wrap:anywhere}
[hidden]{display:none!important}output{display:block;margin-top:1rem}#q{width:min(28rem,78vw)}
"""


def page(start, environ, role):
    lang, theme = parse_preferences(environ)
    labels = LABELS[lang]
    role_name = ROLE_NAMES.get(role, ("Employee", "Сотрудник"))[lang == "ru"]
    js = (ASSETS / "intake.js").read_text(encoding="utf-8")
    digest = base64.b64encode(sha256(js.encode()).digest()).decode()
    csp = PAGE_CSP + f" 'sha256-{digest}'; connect-src 'self'"
    css = (ASSETS / "tokens.css").read_text(encoding="utf-8") + AUTO_DARK_CSS + STYLE
    admin = role in {"R05", "R17"}
    body = f"""<!doctype html><html lang="{lang}" data-theme="{theme}"><head><meta charset="utf-8">
<title>{labels[0]} · EDWall Handover</title><style>{css}</style></head>
<body><nav><strong>EDWall · Handover</strong><a href="?lang=en">English</a><a href="?lang=ru">Русский</a>
{theme_links('/intake', lang, theme)}
<form method="post" action="/logout"><button>{labels[3]}</button></form></nav>
<main data-fields='{escape(json.dumps(FIELD_LABELS[lang], ensure_ascii=False))}' data-labels='{escape(json.dumps(labels, ensure_ascii=False))}' data-role="{escape(role)}">
<header><h1>{labels[0]} · {role_name}</h1></header>
<form id="assignment" {'' if admin else 'hidden'}>
<label>{labels[14]}<input name="key" required></label>
<label>{labels[15]}<input type="number" name="epoch" min="0" step="1" required></label>
<label>{labels[7]}<input name="reason" maxlength="256" required></label>
<button value="{'approve' if role == 'R05' else 'apply'}">{labels[16 if role == 'R05' else 17]}</button>
<button value="revoke">{labels[18]}</button></form>
<section id="tools" hidden><label>{labels[1]}<input id="q" type="search" autocomplete="off"></label>
<button id="export">{labels[2]}</button></section>
<output id="notice" role="status"></output><a hidden id="again" href="/login?lang={lang}">{labels[5]}</a>
<output id="totals"></output><div id="records"></div></main><script>{js}</script></body></html>""".encode()
    start("200 OK", [("Content-Length", str(len(body))), ("Content-Type", "text/html; charset=utf-8"),
                     ("Cache-Control", "no-store"), ("Referrer-Policy", "same-origin"),
                     ("X-Content-Type-Options", "nosniff"), ("Content-Security-Policy", csp)])
    return [body]


class IntakeApplication:
    def __init__(self, catalogue):
        self.catalogue = catalogue

    def __call__(self, environ, start, token, at):
        user = environ.get("REMOTE_USER")
        if not user:
            return response(start, HTTPStatus.UNAUTHORIZED, {"error": "authentication-required"})
        path = environ.get("PATH_INFO")
        method = environ.get("REQUEST_METHOD")
        try:
            if user not in self.catalogue.roles:
                raise PermissionError
            if path == "/intake" and method == "GET":
                return page(start, environ, self.catalogue.roles[user])
            if (path != "/intake/action" or method != "POST"
                    or environ.get("CONTENT_TYPE", "").split(";")[0] != "application/json"):
                raise PermissionError
            size = int(environ.get("CONTENT_LENGTH") or 0)
            if not 0 < size <= 262144:
                raise ValueError
            data = json.loads(environ["wsgi.input"].read(size), object_pairs_hook=unique_members,
                              parse_constant=reject_constant)
            if (not isinstance(data, dict) or not set(data) <=
                    {"action", "key", "epoch", "query", "reason", "hint", "references"}
                    or not isinstance(data.get("action"), str)
                    or any(k in data and not isinstance(data[k], str) for k in ("query", "key", "reason"))
                    or any(k in data and not isinstance(data[k], dict) for k in ("hint", "references"))
                    or ("epoch" in data) != ("key" in data) or "key" in data and not data["key"]
                    or data.get("query") and data["action"] not in ("search", "filter", "suggest", "count", "export")):
                raise PermissionError
            result = self.catalogue.request(token, at, **data)
            return response(start, HTTPStatus.OK, result)
        except (PermissionError, ValueError, RecursionError):
            return response(start, HTTPStatus.FORBIDDEN, {"error": "ACCESS_DENIED"})

