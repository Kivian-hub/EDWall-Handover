"""Single-use local operator form for a fresh training project."""
import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from .epc_workflow import require_access


def create_accounts(auth, project, roles, *, initial_review=False):
    require_access(project in ("NPS", "KOT") and roles and len(set(roles)) == len(roles))
    if initial_review:
        require_access(set(roles) == {"R05", "R13", "R15", "R17"})
    else:
        require_access(set(roles) <= {"R13", "R14", "R15", "R17"})
    logins = {project+"-"+role: secrets.token_urlsafe(21) for role in roles}
    require_access(not any(auth.has_account(user) for user in logins))
    for user, password in logins.items():
        auth.add_user(user, password, role="scoped")
    return logins


class Operator(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def valid(self):
        return (self.path == "/" and self.headers.get_all("Host") == [self.server.host]
                and not self.server.done and time.monotonic() < self.server.deadline)

    def page(self, content):
        raw = ("""<!doctype html><html lang="en"><meta charset="utf-8"><title>EDWall Handover</title>
<style>body{font:17px/1.55 'Segoe UI',sans-serif;max-width:48rem;margin:6vh auto;padding:1em;color-scheme:light dark}
input,button{font:inherit;padding:.5em}td,th{padding:.5em;border-bottom:1px solid #879390}
td{font-family:monospace}button{background:#135e56;color:white}h1{font-size:1.6rem}</style>
<main><h1>EDWall Handover · """ + self.server.project + "</h1>" + content + "</main></html>").encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.valid():
            return self.send_error(403)
        pin = ("""<p><label>Approved download SHA-256 · Согласованная контрольная сумма выгрузки
<input name="pin" size="64" pattern="[0-9a-f]{64}" required></label></p>""" if self.server.incoming else "")
        self.page("""<p>Fresh training project · Новый учебный проект</p><p>""" +
                  " · ".join(self.server.roles) + """</p>
<p>Create only the listed local profiles. No global permissions or business decisions.</p>
<p>Будут созданы только перечисленные местные профили без общих прав и решений по данным.</p>
<form method="post" autocomplete="off">""" + pin + """
<label>Setup code · Код из окна запуска <input name="code" type="password" required></label>
<p><button>Create profiles · Создать профили</button></p></form>""")

    def do_POST(self):
        if not self.valid() or self.headers.get_all("Origin") != ["http://"+self.server.host]:
            return self.send_error(403)
        size = self.headers.get("Content-Length", "")
        if (self.headers.get_content_type() != "application/x-www-form-urlencoded" or not size.isdecimal()
                or len(size) > 4 or not 0 < int(size) <= 512):
            return self.send_error(400)
        data = parse_qs(self.rfile.read(int(size)).decode("ascii", "replace"))
        expected = {"code","pin"} if self.server.incoming else {"code"}
        if set(data) != expected or len(data["code"]) != 1 or not secrets.compare_digest(
                data["code"][0].encode(), self.server.code.encode()):
            return self.send_error(403)
        if self.server.incoming:
            from .addressed import is_digest
            if len(data["pin"]) != 1 or not is_digest(data["pin"][0]):
                return self.send_error(400)
            self.server.pin = data["pin"][0]
        credentials = create_accounts(self.server.auth, self.server.project, self.server.roles,
                                      initial_review=self.server.initial_review)
        self.server.done = True
        rows = "".join(f"<tr><th>{account}</th><td>{password}</td></tr>"
                       for account, password in credentials.items())
        self.page("""<p>Passwords are shown once. Give each participant only their password and close this window.</p>
<p>Пароли показаны один раз. Передайте участникам только их собственные пароли и закройте окно.</p>
<table>""" + rows + "</table>")


def enrol_window(auth, project, roles, incoming=False, *, initial_review=False):
    with HTTPServer(("127.0.0.1", 0), Operator) as server:
        server.incoming, server.pin = incoming, None
        server.initial_review = initial_review
        server.host = "127.0.0.1:" + str(server.server_port)
        server.timeout = 1
        server.code = secrets.token_urlsafe(21)
        server.project, server.roles, server.auth = project, roles, auth
        server.deadline, server.done = time.monotonic()+300, False
        print(json.dumps(dict(setup="http://"+server.host+"/", code=server.code)), flush=True)
        while time.monotonic() < server.deadline and not server.done:
            server.handle_request()
        require_access(server.done)
        return server.pin
