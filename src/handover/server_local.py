"""Launch the Handover Server rehearsal on IPv4 loopback with synthetic inputs."""

import argparse
import errno
from datetime import datetime, timedelta, timezone
from html import escape
from http import HTTPStatus
import json
from pathlib import Path
from socketserver import ThreadingMixIn
import threading
import socket
import sys
import time
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

from .auth import AuthStore
from .collaboration import CollabApplication, CollabWorkspace

from .decision_entry import DecisionEntry
from .decision_server import Case, DecisionServer, response
from .decision_store import DecisionStore
from .decisions import Assessment, ExceptionGrant, Scope, require_aware
from .examples import EXAMPLES, INPUT_NAMES, TRANSFER_NAME, projection_file
from .intake import IntakeError, reference_data, validate_inputs
from .readiness import Position, model_link_positions
from .register import materialize_register
from .ui_theme import PAGE_CSP, AUTO_DARK_CSS, display_query, parse_preferences, theme_suffix, theme_links


HOST = "127.0.0.1"
VERSION = "0.6.5"
PERMISSIONS = {
    "reader": frozenset({"read"}),
    "proposer": frozenset({"read", "decide", "approve-exception"}),
    "reviewer": frozenset({"read", "decide", "approve-exception", "withdraw"}),
}
TRANSFER_PERMISSIONS = {
    "publisher": frozenset({"stage"}),
    "observer": frozenset({"status", "preview"}),
    "activator": frozenset({"activate"}),
}
TRANSFER_ROUTE = "/rehearsal/ct3"
TRANSFER_ROUTES = {f"{TRANSFER_ROUTE}/{action}": action
                   for actions in TRANSFER_PERMISSIONS.values() for action in sorted(actions)}


def transfer_actions(actor, grants):
    """Only a pinned training principal represents a role by name."""
    if grants is None:
        return TRANSFER_PERMISSIONS.get(actor, frozenset())
    return frozenset(action for action in TRANSFER_ROUTES.values() if "rehearsal-" + action in grants)


class ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
    """Local training server: each request runs independently (fixes single-connection timeout)."""

    daemon_threads = True
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            super().server_bind()
        except OSError as error:
            if error.errno not in (errno.EADDRINUSE, errno.EACCES):
                raise
            raise ValueError("This local port is unavailable. Choose a different port. "
                             "Локальный порт недоступен. Выберите другой порт.") from error


def read_identities(path):
    """Read training-only user -> role map; reloaded per request for live revocation."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("identities file must be a JSON object of user -> role")
    unknown = sorted(set(raw.values()) - set(PERMISSIONS) - {"anonymous"})
    if unknown:
        raise ValueError("unknown roles in identities file: " + ", ".join(map(str, unknown)))
    return raw


def _session_token(environ):
    for piece in environ.get("HTTP_COOKIE", "").split(";"):
        name, sep, value = piece.strip().partition("=")
        if sep and name == "ew05_session":
            return value
    return None


_LOGIN_TEXT = {
    "en": {"title": "Handover sign in", "username": "Username", "password": "Password", "signin": "Sign in",
           "required": "Sign in to open this page.",
           "denied": "This page is unavailable. Check your permissions or sign in with another account.",
           "restricted": "This page is unavailable. Ask the training coordinator to check your access.",
           "invalid": "Invalid username or password.", "language": "Language", "theme": "Theme",
           "component": "Collaboration workspace", "skip": "Skip to main content"},
    "ru": {"title": "Вход в Handover", "username": "Имя пользователя", "password": "Пароль", "signin": "Войти",
           "required": "Войдите, чтобы открыть эту страницу.",
           "denied": "Страница недоступна. Проверьте права или войдите под другой учётной записью.",
           "restricted": "Страница недоступна. Попросите координатора учебной проверки уточнить ваши права.",
           "invalid": "Неверное имя пользователя или пароль.", "language": "Язык", "theme": "Тема",
           "component": "Совместная работа", "skip": "Перейти к содержимому"},
}

_LOGIN_CSP = PAGE_CSP


def _login_html(message="", lang="en", theme="light"):
    T = _LOGIN_TEXT[lang]; tparam = theme_suffix(theme)
    tokens = (Path(__file__).with_name("portable") / "tokens.css").read_text(encoding="utf-8")
    language_nav = ('<a href="/login?lang=en' + tparam + '" lang="en">English</a> · '
                    '<a href="/login?lang=ru' + tparam + '" lang="ru">Русский</a>')
    theme_nav = theme_links("/login", lang, theme)
    header = ('<header><nav class="global-nav" aria-label="EDWall Handover"><strong>EDWall · Handover</strong> '
              '<span>' + escape(T["component"]) + '</span></nav></header>')
    body = ('<!doctype html><html lang="' + lang + '" data-theme="' + theme + '"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>' + T["title"] + '</title><style>' + tokens + AUTO_DARK_CSS
            + '*{box-sizing:border-box}body{font:16px/1.5 var(--sans);background:var(--paper);color:var(--ink);margin:0}'
            + '.skip-link{position:absolute;left:-9999px;top:0;background:var(--accent);color:var(--on);padding:8px 12px;z-index:100}'
            + '.skip-link:focus{left:12px;top:12px}'
            + 'main{max-width:32rem;margin:24px auto;padding:1.5rem;background:var(--surface);border:1px solid var(--line);border-top:3px solid var(--accent)}'
            + 'h1{font-family:var(--serif);font-weight:400;margin-top:0.5rem}'
            + 'label{display:block;margin:.75rem 0;color:var(--muted)}'
            + 'input{font:inherit;width:100%;min-height:44px;padding:6px 10px;background:var(--surface);color:var(--ink);border:1px solid var(--rule);border-radius:var(--radius)}'
            + 'button{font:inherit;min-height:44px;padding:6px 16px;background:var(--accent);color:var(--on);border:1px solid var(--accent);border-radius:var(--radius);cursor:pointer}'
            + 'button:hover{text-decoration:underline}'
            + 'a{color:var(--link)}.global-nav{display:flex;gap:12px;flex-wrap:wrap;align-items:center;padding:12px 24px;background:var(--wash);border-bottom:1px solid var(--line)}'
            + '.prefs{display:flex;gap:16px;flex-wrap:wrap;margin-bottom:12px}.prefs a{display:inline-flex;align-items:center;min-height:36px;padding:2px 4px}'
            + '[role=alert]{color:var(--bad);background:var(--badbg);padding:8px 10px}'
            + ':focus-visible{outline:3px solid var(--focus);outline-offset:2px}'
            + '@media (pointer:coarse){.prefs a{min-height:44px}}'
            + '@media (max-width:430px){main{margin:12px;padding:16px}.global-nav{padding:10px 12px}}'
            + '@media print{:root,:root[data-theme=dark],:root[data-theme=auto]{color-scheme:light;--paper:#fff;--surface:#fff;--ink:#132c28;--muted:#3e534b;--line:#aabeb4;--rule:#476059;--accent:#124f43}header,.skip-link,.prefs{display:none}main{margin:0;padding:0;border:0}body{background:#fff}}'
            + '@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}'
            + '</style></head><body>'
            + '<a class="skip-link" href="#main-content">' + escape(T["skip"]) + '</a>'
            + header + '<main id="main-content"><div class="prefs"><nav aria-label="' + escape(T["language"]) + '">' + language_nav + '</nav>'
            + '<nav aria-label="' + escape(T["theme"]) + '">' + theme_nav + '</nav></div>'
            + '<h1>' + T["title"] + '</h1>')
    if message:
        body += '<p role="alert">' + escape(T[message]) + '</p>'
    return body + ('<form method="post" action="/login?lang=' + lang + tparam + '"><label>' + T["username"]
                   + ' <input name="username" autocomplete="username" required></label>'
                   + '<label>' + T["password"] + ' <input name="password" type="password" autocomplete="current-password" required></label>'
                   + '<button>' + T["signin"] + '</button></form></main></body></html>')


def _login_page(start_response, status, language, theme, message=""):
    body = _login_html(message, language, theme).encode("utf-8")
    start_response(f"{status.value} {status.phrase}", [("Content-Type", "text/html; charset=utf-8"),
                   ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                   ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "same-origin"),
                   ("Content-Security-Policy", _LOGIN_CSP)])
    return [body]


def _browser_access_error(environ, start_response, status, login_enabled):
    language, theme = parse_preferences(environ)
    if login_enabled:
        reason = "required" if status == HTTPStatus.UNAUTHORIZED else "denied"
        return _login_page(start_response, status, language, theme, reason)
    # A pinned training role has no sign-in endpoint.
    body = _LOGIN_TEXT[language]["restricted"].encode("utf-8")
    start_response(f"{status.value} {status.phrase}", [("Content-Type", "text/plain; charset=utf-8"),
                   ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                   ("X-Content-Type-Options", "nosniff")])
    return [body]


def build_case(snapshot):
    scope = Scope("SERVER-HO3", snapshot["revision"], snapshot["sources"][0]["revision"])
    rows = [Assessment(item, item.key, "met" if item.met else "unknown")
            for item in model_link_positions(snapshot)]
    equipment = next((row for row in rows if row.position.met), None)
    if equipment is None:
        raise ValueError("The rehearsal requires a confirmed equipment binding.")
    issue = Assessment(Position("L-101", "criticalIssues", "required", False),
                       equipment.object_key, "unmet", True)
    rows.append(issue)
    expires = datetime.fromisoformat("2026-12-24T12:00:00+00:00")
    proposal = ExceptionGrant(scope, "SERVER-DEMO", frozenset({issue.key}),
                              "Temporary exception for an open synthetic observation.",
                              "proposer", expires - timedelta(days=1), expires)
    return Case(snapshot["projectId"], scope, tuple(rows), proposal, "SERVER-DEMO")


def serve(args):
    # A failed bind must not initialize the account store, journals or workspace.
    with ThreadingWSGIServer((HOST, args.port), WSGIRequestHandler) as server:
        run_bound(args, server)


def _local_routes(*, authority, origin, case, auth_store, session_now, delivery, permissions_lock,
                  decisions, identities_file, args, receive_routes, receiver,
                  delivery_paths, collab, transfer, entry, intake=None):
    """Bind request handlers without starting a server or a background thread."""
    def local_app(environ, start_response):
        path = environ.get("PATH_INFO", "")
        if environ.get("HTTP_HOST") != authority:
            return response(start_response, HTTPStatus.BAD_REQUEST, {"error": "invalid-host"})
        if environ.get("REQUEST_METHOD") == "POST":
            request_origin = environ.get("HTTP_ORIGIN")
            if request_origin != origin:
                return response(start_response, HTTPStatus.FORBIDDEN, {"error": "invalid-origin"})
            content_type = environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower()
            if path == case.path and content_type != "application/json":
                return response(start_response, HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                                {"error": "json-required"})
        if auth_store is not None and path in ("/login", "/logout"):
            if path == "/logout":
                if environ.get("REQUEST_METHOD") != "POST":
                    return response(start_response, HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method-not-allowed"})
                token = _session_token(environ)
                if token:
                    auth_store.revoke_session(token, at=session_now())
                suffix = display_query(environ) if environ.get("QUERY_STRING") else ""
                start_response("303 See Other", [("Location", "/login" + suffix),
                    ("Set-Cookie", "ew05_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict"),
                    ("Content-Length", "0")])
                return [b""]
            login_lang, login_theme = parse_preferences(environ)
            if environ.get("REQUEST_METHOD") == "GET":
                return _login_page(start_response, HTTPStatus.OK, login_lang, login_theme)
            fields = CollabApplication.read_form(environ) or {}
            username = fields.get("username", "")
            if auth_store.authenticate(username, fields.get("password", "")):
                token = auth_store.create_session(username, at=session_now(), ttl_seconds=3600)
                query = display_query(environ)
                caps = auth_store.capabilities(username)
                target = (delivery.landing(username, caps, query) if delivery and "read" not in caps
                          else "/collab" + query)
                if intake:
                    target = "/intake" + query
                start_response("303 See Other", [("Location", target),
                    ("Set-Cookie", "ew05_session=" + token + "; Path=/; HttpOnly; SameSite=Strict; Max-Age=3600"),
                    ("Content-Length", "0"),
                    ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer")])
                return [b""]
            return _login_page(start_response, HTTPStatus.UNAUTHORIZED, login_lang, login_theme, "invalid")
        environ["handover.login"] = auth_store is not None
        environ.pop("REMOTE_USER", None)
        if auth_store is not None:
            token = _session_token(environ)
            who = auth_store.resolve_session(token, at=session_now()) if token else None
            if who:
                environ["REMOTE_USER"] = who
                with permissions_lock:
                    decisions.permissions[who] = auth_store.capabilities(who)
        elif identities_file is not None:
            # Training-only identity map is re-read per request so a revocation is immediate.
            try:
                current = read_identities(identities_file)
            except (OSError, ValueError):
                current = {}
            who = environ.get("HTTP_X_EW05_PRINCIPAL")
            if who in current:
                environ["REMOTE_USER"] = who
                with permissions_lock:
                    decisions.permissions[who] = PERMISSIONS.get(current[who], frozenset())
        elif args.principal != "anonymous":
            environ["REMOTE_USER"] = args.principal
        if intake:
            # Isolate even direct legacy URLs from the named intake workspace.
            if (auth_store is not None and not environ.get("REMOTE_USER") and path == "/intake"
                    and environ["REQUEST_METHOD"] == "GET" and "text/html" in environ.get("HTTP_ACCEPT", "")):
                return _browser_access_error(environ, start_response, HTTPStatus.UNAUTHORIZED, True)
            return intake(environ, start_response, _session_token(environ), session_now())
        if path in receive_routes:
            return receiver(environ, start_response, receive_routes[path])
        # A form left open in another tab may outlive its session or read access.
        wants_html = environ.get("HTTP_ACCEPT", "").split(",")[0].strip().lower() == "text/html"
        browser_form = (environ.get("REQUEST_METHOD") == "POST"
                        and path in {"/collab/withdraw", "/delivery/customer", "/delivery/dispatch"}
                        and content_type == "application/x-www-form-urlencoded")
        browser_submission = (environ.get("REQUEST_METHOD") == "POST"
                              and path in {"/collab/attachments", "/collab/import", "/collab/jobs"})
        browser_page = wants_html and (environ.get("REQUEST_METHOD") == "GET" or browser_form or browser_submission)
        workspace_path = path == "/collab" or path.startswith("/collab/")
        if browser_page and (workspace_path or path in delivery_paths) and not environ.get("REMOTE_USER"):
            return _browser_access_error(environ, start_response, HTTPStatus.UNAUTHORIZED, auth_store is not None)
        if path in delivery_paths:
            return delivery(environ, start_response)
        if workspace_path:
            if not environ.get("REMOTE_USER"):
                return response(start_response, HTTPStatus.UNAUTHORIZED,
                                {"error": "authentication-required"})
            if browser_page and not collab.allowed(environ):
                return _browser_access_error(environ, start_response, HTTPStatus.FORBIDDEN, auth_store is not None)
            return collab(environ, start_response)
        if path.startswith(TRANSFER_ROUTE + "/"):
            if transfer is not None and path in TRANSFER_ROUTES:
                return transfer(environ, start_response, TRANSFER_ROUTES[path])
            return response(start_response, HTTPStatus.NOT_FOUND, {"error": "not-found"})
        return entry(environ, start_response)

    return local_app


def run_bound(args, server):
    if args.at is not None:
        at = datetime.fromisoformat(args.at)
    elif (getattr(args, "receive_policy", None) or getattr(args, "access_catalog", None)
          or getattr(args, "epc_review", None) or getattr(args, "supply_review", None)):
        at = datetime.now(timezone.utc)
    else:
        at = datetime.fromisoformat("2026-12-24T11:59:59+00:00")
    require_aware(at)
    snapshot = materialize_register(*(projection_file(args.fixtures, flow).read_bytes() for flow in INPUT_NAMES))
    case = build_case(snapshot)
    identities_file = getattr(args, "identities_file", None)
    auth_db = getattr(args, "auth_db", None)
    receive_policy = getattr(args, "receive_policy", None)
    delivery_plan = getattr(args, "delivery_plan", None)
    if auth_db is not None and identities_file is not None:
        raise ValueError("use --auth-db or --identities-file, not both")
    if receive_policy is not None and auth_db is None:
        raise ValueError("--receive-policy requires --auth-db")
    if delivery_plan is not None and receive_policy is None:
        raise ValueError("--delivery-plan requires --receive-policy")
    # Resolve optional modules before creating any workspaces or account databases.
    try:
        if receive_policy is not None:
            from .server_receive import ROUTES, RegisteredReceiver
        if delivery_plan is not None:
            from .server_delivery import DELIVERY_PATHS, DeliveryRoutes, RegisteredDelivery
        if args.ct3_rehearsal:
            from .server_transfer import TransferRehearsal
    except ModuleNotFoundError as error:
        if (error.name or "").split(".")[0] not in {"edwall_contracts", "tectum"}:
            raise
        raise ValueError("Install edwall-contracts 0.1.4 from an authorized source for transfers and delivery.\n"
                         "Для обмена и выдачи установите edwall-contracts 0.1.4 из разрешённого источника.") from error
    catalog_path = getattr(args, "access_catalog", None)
    epc_path = getattr(args, "epc_review", None)
    if bool(epc_path) != bool(getattr(args, "epc_sha256", None)) or epc_path and (catalog_path or args.at):
        raise ValueError("Use --epc-review with --epc-sha256 and current time in an isolated project.")
    supply_path = getattr(args, "supply_review", None)
    if (bool(supply_path) != bool(getattr(args, "supply_sha256", None))
            or supply_path and (catalog_path or epc_path or args.at or delivery_plan)):
        raise ValueError("Use --supply-review with --supply-sha256 and current time in an isolated project.")
    if (catalog_path or epc_path or supply_path) and (not auth_db or receive_policy or args.ct3_rehearsal or args.principal != "anonymous"):
        raise ValueError("The intake catalogue requires an isolated named server with --auth-db.")
    auth_store = AuthStore(auth_db) if auth_db is not None else None
    intake = None
    if supply_path:
        auth_store.supply_state = getattr(args, "supply_state", None)
        if auth_store.supply_state and auth_store.supply_state.resolve() == auth_db.resolve():
            raise ValueError("Keep sign-in and project files separate.")
        from .epc_http import Application
        from .supply_workflow import SupplyReview
        from .supply_intake import Intake
        from .supply_ds import DSReview
        from .supply_cases import Cases
        from .supply_customer import CustomerHistory
        from .supply_operating import OperatingReview
        from .supply_audited import AuditedSupply
        from .supply_monthly import Monthly
        cls = (Monthly if args.supply_monthly else AuditedSupply if args.supply_audited else OperatingReview if args.supply_operating else CustomerHistory if args.supply_customer else Intake if args.supply_baseline else DSReview if args.supply_ds
               else Cases if args.supply_cases else SupplyReview)
        intake = Application(cls(supply_path, args.supply_sha256, auth_store), supply=True)
    if epc_path:
        from .epc_http import Application
        from .epc_workflow import Review
        intake = Application(Review(epc_path, args.epc_sha256, auth_store))
    if catalog_path:
        from .intake_http import IntakeApplication
        from .scoped import Catalogue
        intake = IntakeApplication(Catalogue(catalog_path, auth_store))
    identities = read_identities(identities_file) if identities_file else None
    if auth_store is not None:
        permissions = {user: auth_store.capabilities(user) for user in auth_store.list_usernames()}
    elif identities is not None:
        permissions = {user: PERMISSIONS.get(role, frozenset()) for user, role in identities.items()}
    else:
        permissions = dict(PERMISSIONS)
    decisions = DecisionServer(DecisionStore(args.data_dir / "decisions.sqlite"), case,
                               permissions, lambda: at)
    permissions_lock = threading.Lock()
    started_monotonic = time.monotonic()

    def session_now():
        return at + timedelta(seconds=time.monotonic() - started_monotonic)

    workspace = CollabWorkspace(args.data_dir / "collab.sqlite")

    def stats():
        hist = decisions.store.history(case.project, case.scope)
        statuses = {}
        for e in hist:
            statuses[e.decision.status] = statuses.get(e.decision.status, 0) + 1
        return {"decisions": len(hist), "statuses": statuses,
                "attachments": len(workspace.list_attachments())}

    workspace.stats_provider = stats
    from .document_register import DocumentRegister
    collab = CollabApplication(decisions, workspace, lambda: at)
    collab.documents = DocumentRegister(workspace, snapshot)
    receiver = None
    receive_routes = {}
    delivery = None
    delivery_paths = frozenset()
    def transfer_clock():
        return session_now().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if receive_policy is not None:
        receive_routes = ROUTES
        receiver = RegisteredReceiver(
            args.data_dir / "registered-receive.sqlite", policy_path=receive_policy,
            project_id=case.project, capabilities=auth_store.capabilities,
            clock=transfer_clock,
        )
    if delivery_plan is not None:
        delivery_paths = DELIVERY_PATHS
        paths = delivery_plan if isinstance(delivery_plan, list) else [delivery_plan]
        delivery = DeliveryRoutes([RegisteredDelivery(path, args.fixtures, receiver, auth_store.capabilities,
                                                      transfer_clock) for path in paths])
    transfer = None
    if args.ct3_rehearsal:
        timestamp = at.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        fixture = EXAMPLES / TRANSFER_NAME if EXAMPLES.is_dir() else Path("fixtures/ct3-server/packets.json")
        def training_actions(actor):
            if auth_store is not None:
                return transfer_actions(actor, auth_store.capabilities(actor))
            # The identity file contains decision roles only.
            return transfer_actions(actor, () if identities_file is not None else None)

        transfer = TransferRehearsal(args.data_dir / "ct3-rehearsal.sqlite", fixture,
                                     training_actions, lambda: timestamp)
    authority = f"{HOST}:{server.server_port}"
    origin = "http://" + authority
    entry = DecisionEntry(decisions, origin=origin)

    local_app = _local_routes(
        authority=authority,
        origin=origin,
        case=case,
        auth_store=auth_store,
        session_now=session_now,
        delivery=delivery,
        permissions_lock=permissions_lock,
        decisions=decisions,
        identities_file=identities_file,
        args=args,
        receive_routes=receive_routes,
        receiver=receiver,
        delivery_paths=delivery_paths,
        collab=collab,
        transfer=transfer,
        entry=entry, intake=intake,
    )
    if getattr(args, "support_journal", False):
        from .support_journal import with_journal
        local_app = with_journal(local_app, args.data_dir / "support.sqlite", VERSION, case.path)
    server.set_app(local_app)
    if getattr(args, "stop_on_eof", False):
        def watch_parent():
            while sys.stdin.buffer.read(1):
                pass
            server.shutdown()
        threading.Thread(target=watch_parent, daemon=True).start()
    print(json.dumps({
        "version": VERSION, "origin": origin, "form": entry.path, "review": entry.review, "decisions": case.path,
        "principal": args.principal, "identityMode": "auth-db" if auth_store is not None else ("identities-file" if identities_file else "pinned"),
        "login": "/login" if auth_store is not None else None,
        "project": intake.catalogue.project if intake else case.project, "revision": None if intake else case.scope.revision,
        "collab": "/intake" if intake else "/collab",
        "registeredReceive": ({"syntheticOnly": True, "policySha256": receiver.policy_sha256,
                               "routes": {action: path for path, action in receive_routes.items()}}
                              if receiver is not None else None),
        "registeredDelivery": sorted(delivery_paths) if delivery is not None else None,
        "ct3Rehearsal": ({action: path for path, action in TRANSFER_ROUTES.items()}
                         if transfer is not None else None),
    }), flush=True)
    if not intake:
        collab.documents.connect(snapshot["revision"])
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if collab.documents.peer:
            collab.documents.peer.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    launch = commands.add_parser("serve")
    launch.add_argument("--data-dir", type=Path, required=True)
    launch.add_argument("--fixtures", type=Path, default=EXAMPLES if EXAMPLES.is_dir() else Path("fixtures/ho-1-pre"))
    launch.add_argument("--stop-on-eof", action="store_true",
                        help="Stop when the launching process closes standard input")
    launch.add_argument("--port", type=int, default=0)
    launch.add_argument("--principal", choices=("anonymous", *PERMISSIONS, *TRANSFER_PERMISSIONS),
                        default="anonymous")
    launch.add_argument("--identities-file", type=Path,
                        help="training-only JSON user->role map, re-read per request")
    launch.add_argument("--auth-db", type=Path,
                        help="SQLite users/sessions database; enables cookie login and capability ACL")
    launch.add_argument("--supply-state", type=Path, help="Separate portable training event store")
    profile = launch.add_mutually_exclusive_group()
    profile.add_argument("--supply-monthly", action="store_true", help="Receive released Audit tags and equipment separately")
    profile.add_argument("--supply-audited", action="store_true", help="Receive actual checked Supply and Audit transfers")
    profile.add_argument("--supply-operating", action="store_true", help="Recheck corrected maintenance records")
    profile.add_argument("--supply-customer", action="store_true", help="R14 historical package review")
    profile.add_argument("--supply-cases", action="store_true", help="Addressed asset corrections")
    profile.add_argument("--supply-ds", action="store_true", help="Named party register presentation")
    profile.add_argument("--supply-baseline", action="store_true", help="Record initial correction requests only")
    launch.add_argument("--supply-review", type=Path, help="Approved local training Supply project")
    launch.add_argument("--supply-sha256", help="Independently recorded Supply project SHA-256")
    launch.add_argument("--epc-review", type=Path, help="Local pinned EPC training review")
    launch.add_argument("--epc-sha256", help="Independently approved review file SHA-256")
    launch.add_argument("--access-catalog", type=Path,
                        help="Use only named intake assignments for this project (--auth-db required)")
    launch.add_argument("--receive-policy", type=Path,
                        help="register pinned synthetic publications for the loopback receiver (requires --auth-db)")
    launch.add_argument("--delivery-plan", type=Path, action="append",
                        help="register an exact synthetic handover set and its complete assessment (requires --receive-policy)")
    launch.add_argument("--support-journal", action="store_true",
                        help="Keep up to 500 anonymous refusal references locally")
    lookup = commands.add_parser("support")
    lookup.add_argument("--data-dir", type=Path, required=True)
    lookup.add_argument("--lang", choices=("en", "ru"), default="en")
    lookup.add_argument("reference")
    launch.add_argument("--ct3-rehearsal", action="store_true")
    launch.add_argument("--at", help="Override the local rehearsal clock with an ISO 8601 time with offset")
    auth_add = commands.add_parser("auth-add")
    auth_add.add_argument("--auth-db", type=Path, required=True)
    auth_add.add_argument("--username", required=True)
    passwords = auth_add.add_mutually_exclusive_group()
    passwords.add_argument("--password-stdin", action="store_true", help="Read one line from a pipe")
    passwords.add_argument("--password", help="Legacy non-interactive mode. Omit to prompt privately.")
    auth_add.add_argument("--role", choices=("reader", "proposer", "reviewer", "admin", "scoped"), default="reader")
    auth_add.add_argument("--capability", action="append", default=[])
    validate = commands.add_parser("validate-inputs")
    validate.add_argument("standard", type=Path)
    validate.add_argument("audit", type=Path)
    validate.add_argument("model", type=Path, nargs="?")

    args = parser.parse_args()
    try:
        if args.command == "serve":
            serve(args)
        elif args.command == "support":
            import sqlite3
            from .support_journal import find, note
            try:
                row = find(args.data_dir / "support.sqlite", args.reference)
            except sqlite3.Error:
                parser.exit(2, "Журнал недоступен.\n" if args.lang == "ru" else "History unavailable.\n")
            if row is None:
                parser.exit(1, "Обращение не найдено.\n" if args.lang == "ru" else "Reference not found.\n")
            print(note(**row, lang=args.lang))
        elif args.command == "auth-add":
            from .auth import AuthStore
            if args.password_stdin:
                import sys
                if sys.stdin.isatty():
                    parser.error("Use a pipe for --password-stdin or omit it for a private prompt")
                args.password = sys.stdin.readline().rstrip("\r\n")
                if not args.password:
                    parser.error("No password received")
            elif args.password is None:
                from getpass import getpass
                args.password = getpass("New user password: ")
            store = AuthStore(args.auth_db)
            store.add_user(args.username, args.password, role=args.role, capabilities=args.capability)
            print(json.dumps({"added": args.username, "role": args.role, "capabilities": sorted(store.capabilities(args.username))}))
        else:
            model = args.model.read_bytes() if args.model else None
            refs = validate_inputs(args.standard.read_bytes(), args.audit.read_bytes(), model)
            print(json.dumps([reference_data(ref) for ref in refs]))
    except IntakeError as error:
        parser.exit(2, json.dumps({"code": error.code, "location": error.location}) + "\n")
    except (OSError, ValueError) as error:
        parser.exit(2, str(error) + "\n")


if __name__ == "__main__":
    main()
