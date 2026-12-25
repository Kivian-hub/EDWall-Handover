"""Issue a pinned synthetic E20 archive and receive a separate E21 outcome."""

from hashlib import sha256
from html import escape
from http import HTTPStatus
from io import BytesIO
import json
from pathlib import Path
from urllib.parse import parse_qs
from zipfile import BadZipFile, ZipFile
import zlib

from edwall_contracts.projection import ID, SHA, _match
from tectum.contracts.transport import safe_path
from tectum.contracts.validation import ContractError, limit, parse, require

from .decision_server import response
from .exchange_out import E21_OUTCOMES, build_e30_status, record_e21_response
from .server_receive import reference
from .staging import reference_data
from .ui_theme import parse_preferences


DELIVERY_PATHS = {"/delivery", "/delivery/issue", "/delivery/package", "/delivery/response", "/delivery/customer"}
INPUTS = {"E04", "E16", "E17"}
MAX_PACKAGE = 16 * 1024 * 1024
MAX_MANIFEST = 128 * 1024
MAX_FILES = 512
RELEASE_FIELDS = {"purpose", "releaseId", "releaseRevision", "baselineId", "baselineRevision",
                  "recipientId", "scope", "items", "files", "exceptions", "packageSha256"}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return sha256(value).hexdigest()


def bounded(path, size):
    with path.open("rb") as file:
        raw = file.read(size + 1)
    limit(len(raw), size, "file")
    return raw


def local_member(root, name):
    require(isinstance(name, str) and Path(name).name == name,
            "delivery.path", "filename in plan directory")
    safe_path("data/" + name)
    path = root / name
    require(path.resolve(strict=True) == path and path.is_file(), "delivery.path", "local regular file")
    return path


class RegisteredDelivery:
    """The operator supplies a bounded release plan for one training handover set."""

    def __init__(self, plan_path, fixtures, receiver, capabilities, clock):
        root = plan_path.resolve(strict=True).parent
        plan = parse(bounded(plan_path, MAX_MANIFEST))
        require(type(plan) is dict and plan.keys() == {"schema", "baselineSha256", "inputs", "archive",
                                                     "archiveSha256", "assessment", "assessmentSha256"}
                and plan["schema"] == "handover-local-delivery/1" and type(plan["inputs"]) is dict
                and plan["inputs"].keys() == INPUTS
                and all(_match(plan[key], SHA) for key in ("baselineSha256", "archiveSha256", "assessmentSha256")),
                "delivery.plan", "bounded registered delivery plan")
        self.receiver = receiver
        self.capabilities = capabilities
        self.clock = clock
        self.baseline_sha = plan["baselineSha256"]
        self.inputs = {flow: reference_data(reference(pin)) for flow, pin in plan["inputs"].items()}
        for flow, pin in self.inputs.items():
            require(receiver.permits_reference(reference(pin), flow), "delivery.inputs", "registered publication")
        self.archive_name = plan["archive"]
        self.archive_sha = plan["archiveSha256"]
        self.archive = bounded(local_member(root, self.archive_name), MAX_PACKAGE)
        require(digest(self.archive) == self.archive_sha, "delivery.archive", "pinned ZIP", "DIGEST_MISMATCH")
        self.release = self.read_release()
        self.key = self.release["releaseId"] + "/" + self.release["releaseRevision"]
        self.assessment_sha = plan["assessmentSha256"]
        raw = bounded(local_member(root, plan["assessment"]), MAX_PACKAGE)
        assessment = parse(raw)
        require(digest(raw) == self.assessment_sha and type(assessment) is dict and
                assessment.get("completeUnderProfile") is True and type(assessment.get("scope")) is dict and
                assessment["scope"] == {key: item for key, item in self.release["scope"].items() if key != "synthetic"},
                "delivery.assessment", "pinned complete assessment for release scope")
        self.validate_assessment_inputs(assessment, fixtures)
        self.issue_record = {"release": self.release, "inputs": self.inputs, "baselineSha256": self.baseline_sha,
                             "archiveSha256": self.archive_sha, "assessmentSha256": self.assessment_sha,
                             "policySha256": receiver.policy_sha256}

    def read_release(self):
        try:
            with ZipFile(BytesIO(self.archive)) as bundle:
                names = bundle.infolist()
                limit(len(names), MAX_FILES, "delivery.files")
                limit(sum(entry.file_size for entry in names), MAX_PACKAGE, "delivery.bytes")
                require(len({entry.filename for entry in names}) == len(names)
                        and all(not entry.is_dir() for entry in names),
                        "delivery.files", "safe unique archive members")
                for entry in names:
                    safe_path("data/" + entry.filename)
                require("E20.json" in bundle.namelist(), "delivery.release", "E20 manifest")
                limit(bundle.getinfo("E20.json").file_size, MAX_MANIFEST, "delivery.manifest")
                release = parse(bundle.read("E20.json"))
                self.validate_release(release)
                remaining = set(bundle.namelist()) - {"E20.json"}
                for item in release["files"]:
                    require(type(item) is dict and item.keys() == {"path", "bytes", "sha256"}
                            and isinstance(item["path"], str) and item["path"] in remaining
                            and type(item["bytes"]) is int and _match(item["sha256"], SHA),
                            "delivery.files", "pinned member manifest")
                    member = bundle.getinfo(item["path"])
                    require(member.file_size == item["bytes"] and digest(bundle.read(member)) == item["sha256"],
                            "delivery.files", "original member bytes", "DIGEST_MISMATCH")
                    remaining.remove(item["path"])
                require(not remaining, "delivery.files", "all members covered by E20")
                return release
        except (BadZipFile, RuntimeError, NotImplementedError, zlib.error) as error:
            raise ContractError(locator="delivery.archive", expected="valid readable ZIP") from error

    def validate_release(self, release):
        require(type(release) is dict and release.keys() == RELEASE_FIELDS and release["purpose"] == "E20"
                and all(_match(release[key], ID) for key in ("releaseId", "releaseRevision", "baselineId",
                                                            "baselineRevision", "recipientId"))
                and type(release["scope"]) is dict
                and release["scope"].keys() == {"projectId", "scopeId", "stage", "synthetic", "recipientId"}
                and release["scope"]["projectId"] == self.receiver.project_id
                and release["scope"]["scopeId"] == self.receiver.scope and release["scope"]["synthetic"] is True
                and release["scope"]["recipientId"] == release["recipientId"]
                and isinstance(release["scope"]["stage"], str) and bool(release["scope"]["stage"].strip())
                and all(type(release[key]) is list for key in ("items", "files", "exceptions"))
                and bool(release["files"]), "delivery.release", "complete synthetic E20")
        unsigned = {key: value for key, value in release.items() if key != "packageSha256"}
        require(digest(canonical(unsigned)) == release["packageSha256"], "delivery.release", "exact E20 hash",
                "DIGEST_MISMATCH")

    def validate_assessment_inputs(self, assessment, fixtures):
        require(assessment.get("publications") is not None and type(assessment["publications"]) is list,
                "delivery.assessment.publications", "pinned inputs")
        seen = set()
        for pub in assessment["publications"]:
            require(type(pub) is dict and isinstance(pub.get("flow"), str) and pub["flow"] in INPUTS
                    and pub["flow"] not in seen and pub.get("projectId") == self.receiver.project_id
                    and _match(pub.get("sha256"), SHA), "delivery.assessment.publications", "project input")
            flow = pub["flow"]
            raw = bounded(fixtures / (flow.lower() + ".json"), MAX_PACKAGE)
            projection = parse(raw)
            require(digest(raw) == pub["sha256"] and type(projection) is dict and
                    projection.get("upstream") == self.inputs[flow], "delivery.assessment.publications",
                    "assessment and startup projection pinned to an active package")
            seen.add(flow)
        require(seen == INPUTS, "delivery.assessment.publications", "E04/E16/E17")

    def __call__(self, environ, start_response):
        actor = environ.get("REMOTE_USER")
        if not actor:
            return response(start_response, HTTPStatus.UNAUTHORIZED, {"error": "authentication-required"})
        path, method = environ["PATH_INFO"], environ.get("REQUEST_METHOD")
        capability = {"/delivery": "delivery-read", "/delivery/issue": "delivery-issue",
                      "/delivery/package": "delivery-respond", "/delivery/response": "delivery-respond",
                      "/delivery/customer": "delivery-respond"}[path]
        customer = capability == "delivery-respond"
        if capability not in self.capabilities(actor) or (customer and actor != self.release["recipientId"]):
            return response(start_response, HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        if path == "/delivery/customer":
            return self.customer_page(environ, start_response, actor, method)
        expected_method = "POST" if path in ("/delivery/issue", "/delivery/response") else "GET"
        if method != expected_method:
            return response(start_response, HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method-not-allowed"})
        try:
            data = self.read_request(environ, path) if method == "POST" else None
            result = self.receiver.store.transact(self.receiver.project_id, "Handover",
                                                  lambda state: self.operation(state, path, actor, data))
        except ContractError as error:
            status = {"DELIVERY_UNAVAILABLE": HTTPStatus.NOT_FOUND, "STATE_CONFLICT": HTTPStatus.CONFLICT,
                      "IDEMPOTENCY_CONFLICT": HTTPStatus.CONFLICT, "DIGEST_MISMATCH": HTTPStatus.CONFLICT,
                      "INPUT_LIMIT": HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                      "MEDIA_TYPE": HTTPStatus.UNSUPPORTED_MEDIA_TYPE}.get(error.code, HTTPStatus.BAD_REQUEST)
            return response(start_response, status, {"error": error.code, "location": error.locator})
        if path == "/delivery/package":
            start_response("200 OK", [("Content-Type", "application/zip"), ("Content-Length", str(len(self.archive))),
                                      ("Content-Disposition", 'attachment; filename="E20.zip"'),
                                      ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")])
            return [self.archive]
        return response(start_response, HTTPStatus.OK, result)

    @staticmethod
    def request_bytes(environ, media):
        require(environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower() == media,
                "request.media", media, "MEDIA_TYPE")
        length = environ.get("CONTENT_LENGTH", "")
        require(length.isascii() and length.isdecimal() and 0 < len(length) <= 5,
                "request.length", "decimal content length")
        size = int(length)
        limit(size, 4096, "request.length")
        raw = environ["wsgi.input"].read(size)
        require(size > 0 and len(raw) == size, "request.length", "complete body")
        return raw

    def read_request(self, environ, path):
        return self.validate_request(parse(self.request_bytes(environ, "application/json")), path)

    def validate_request(self, data, path):
        keys = {"packageSha256"} if path == "/delivery/issue" else {"packageSha256", "requestId", "outcome", "notes"}
        require(type(data) is dict and data.keys() == keys, "request", "exact operation fields")
        require(data["packageSha256"] == self.release["packageSha256"], "request.packageSha256", "exact E20 pin",
                "DIGEST_MISMATCH")
        if path == "/delivery/response":
            require(_match(data["requestId"], ID) and isinstance(data["outcome"], str)
                    and data["outcome"] in E21_OUTCOMES - {"receipt_only"} and type(data["notes"]) is list
                    and len(data["notes"]) <= 4 and all(isinstance(note, str) and 0 < len(note.strip())
                                                       and len(note) <= 512 for note in data["notes"]),
                    "request", "customer decision")
        return data

    def customer_page(self, environ, start_response, actor, method):
        language, theme = parse_preferences(environ)
        if method not in ("GET", "POST"):
            return response(start_response, HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method-not-allowed"})
        error = None
        if method == "POST":
            try:
                raw = self.request_bytes(environ, "application/x-www-form-urlencoded")
                fields = parse_qs(raw.decode("ascii"), keep_blank_values=True, strict_parsing=True, max_num_fields=3)
                require(fields.keys() == {"packageSha256", "outcome", "notes"}
                        and all(len(values) == 1 for values in fields.values()), "customer.form", "exact form fields")
                data = {key: row[0] for key, row in fields.items()}
                data["requestId"] = "E21-FORM-" + self.release["packageSha256"][:16]
                data["notes"] = [data["notes"].strip()] if data["notes"].strip() else []
                self.validate_request(data, "/delivery/response")
                self.receiver.store.transact(self.receiver.project_id, "Handover", lambda state: self.operation(
                    state, "/delivery/response", actor, data))
                start_response("303 See Other", [("Location", f"/delivery/customer?lang={language}&theme={theme}"),
                                                  ("Cache-Control", "no-store"), ("Content-Length", "0")])
                return [b""]
            except ValueError as problem:
                error = problem.code if isinstance(problem, ContractError) else "INVALID_FORM"
        view = self.receiver.store.transact(self.receiver.project_id, "Handover",
                                            lambda state: self.operation(state, "/delivery", actor, None))
        ru = language == "ru"
        title = "Приёмка комплекта" if ru else "Handover set acceptance"
        labels = {"accepted": "Принято" if ru else "Accepted",
                  "accepted_with_comments": "Принято с замечаниями" if ru else "Accepted with comments",
                  "rejected": "Отклонено" if ru else "Rejected"}
        action = f"/delivery/customer?lang={language}&amp;theme={theme}"
        package_sha = escape(self.release["packageSha256"])
        body = (f'<h1>{title}</h1><p>{escape(self.release["releaseId"])} / {escape(self.release["releaseRevision"])}</p>'
                f'<p><code>{package_sha}</code></p>')
        if view["issue"] is None:
            body += "<p>" + ("Комплект ожидает выдачи." if ru else "The handover set awaits issue.") + "</p>"
        else:
            body += '<p><a href="/delivery/package">' + ("Скачать комплект E20" if ru else "Download E20 set") + "</a></p>"
            if view["decision"] is not None:
                decision = view["decision"]
                body += f'<h2>E21 · {labels[decision["response"]["outcome"]]}</h2><p><code>{decision["sha256"]}</code></p>'
                notes = decision["response"]["notes"]
                if notes:
                    body += "<ul>" + "".join(f"<li>{escape(note)}</li>" for note in notes) + "</ul>"
            else:
                options = "".join(f'<option value="{value}">{label}</option>' for value, label in labels.items())
                notice = f'<p role="alert">{escape(error)}</p>' if error else ""
                body += (notice + f'<form method="post" action="{action}">'
                         f'<input type="hidden" name="packageSha256" value="{package_sha}">'
                         + ('<label>Решение' if ru else '<label>Decision') + f'<select name="outcome">{options}</select></label>'
                         + ('<label>Замечания' if ru else '<label>Comments') + '<textarea name="notes" maxlength="512"></textarea></label>'
                         + ('<button>Записать решение E21</button>' if ru else '<button>Record E21 decision</button>') + '</form>')
        notice = "Учебный комплект · синтетические данные" if ru else "Training handover · synthetic data"
        other_lang = "en" if ru else "ru"
        lang_label = "EN" if ru else "RU"
        active_theme = "dark" if theme == "dark" else "light"
        other_theme = "light" if active_theme == "dark" else "dark"
        theme_label = ("Светлая" if active_theme == "dark" else "Тёмная") if ru else ("Light" if active_theme == "dark" else "Dark")
        skip_label = "Перейти к содержимому" if ru else "Skip to main content"
        lang_href = f"/delivery/customer?lang={other_lang}&amp;theme={active_theme}"
        theme_href = f"/delivery/customer?lang={language}&amp;theme={other_theme}"
        html = (
            f'<!doctype html><html lang="{language}" data-theme="{active_theme}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>'
            '<style>'
            ':root{color-scheme:light;--sans:"Segoe UI",Arial,sans-serif;--serif:Georgia,"Times New Roman",serif;'
            '--mono:Consolas,"Courier New",monospace;--paper:#f8f7ef;--surface:#fdfcf6;--ink:#173b34;--muted:#51685f;'
            '--line:#c9d1c6;--wash:#edf1e9;--accent:#124f43;--on:#fff;--active:#a14021;--link:#095b4f;--rule:#647d72;'
            '--focus:#126f9c;--bad:#a93633;--badbg:#ffebe8;--radius:1px;--control:42px}'
            ':root[data-theme=dark]{color-scheme:dark;--paper:#101f20;--surface:#162829;--ink:#e1eee5;--muted:#abc1b8;'
            '--line:#394f4e;--wash:#1a3131;--accent:#a7ddc4;--on:#102b25;--active:#ffb685;--link:#a6dfcb;--rule:#7a9a92;'
            '--focus:#86d1f7;--bad:#ffb19b;--badbg:#512f2a}'
            '*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.5 var(--sans)}'
            '.skip-link{position:absolute;left:-9999px;top:0;background:var(--accent);color:var(--on);padding:8px 12px;z-index:10}'
            '.skip-link:focus{left:12px;top:12px}'
            'header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;'
            'padding:12px clamp(16px,4vw,48px);background:var(--surface);border-bottom:1px solid var(--line)}'
            '.controls{display:flex;flex-wrap:wrap;gap:8px;align-items:center}'
            '.controls a{display:inline-flex;align-items:center;min-height:var(--control);padding:6px 12px;'
            'border:1px solid var(--rule);border-radius:var(--radius);color:var(--link);text-decoration:none;background:var(--surface)}'
            '.controls a:hover{background:var(--wash)}'
            'main{max-width:54rem;margin:28px auto;padding:24px;background:var(--surface);border:1px solid var(--line);border-top:3px solid var(--accent)}'
            '.stamp{display:inline-block;border:1px solid var(--active);color:var(--active);padding:4px 9px;font-size:.82rem;font-weight:600}'
            'h1,h2{font-family:var(--serif);font-weight:400;line-height:1.15}code{font-family:var(--mono);overflow-wrap:anywhere}'
            'a{color:var(--link)}label{display:grid;gap:4px;margin:12px 0;color:var(--muted)}'
            'select,textarea,button{font:inherit;color:var(--ink);background:var(--surface);border:1px solid var(--rule);'
            'border-radius:var(--radius);min-height:var(--control);padding:7px 10px}'
            'textarea{width:min(38rem,100%);min-height:6rem}button{cursor:pointer;background:var(--accent);color:var(--on);border-color:var(--accent)}'
            'button:hover{text-decoration:underline}[role=alert]{color:var(--bad);background:var(--badbg);padding:8px 10px}'
            ':focus-visible{outline:3px solid var(--focus);outline-offset:2px}'
            '@media print{:root,:root[data-theme=dark]{color-scheme:light;--paper:#fff;--surface:#fff;--ink:#132c28;--muted:#3e534b;--line:#aabeb4;--rule:#476059;--accent:#124f43;--active:#8a3118}'
            'header,.skip-link{display:none}main{margin:0;padding:0;border:0}body{background:#fff}}'
            '@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}'
            f'</style></head><body><a class="skip-link" href="#main-content">{skip_label}</a>'
            f'<header><strong>EDWall · Handover</strong><nav class="controls" aria-label="Preferences">'
            f'<a href="{lang_href}">{lang_label}</a><a href="{theme_href}">{theme_label}</a></nav></header>'
            f'<main id="main-content"><p class="stamp">{notice}</p>{body}</main></body></html>'
        ).encode()
        start_response("400 Bad Request" if error else "200 OK",
                       [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(html))),
                        ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                        ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'")])
        return [html]

    def operation(self, state, path, actor, data):
        deliveries = state.get("handoverDeliveries", {})
        current = deliveries.get(self.key)
        if current is not None:
            require(all(current["issue"].get(key) == value for key, value in self.issue_record.items()),
                    "delivery.plan", "unchanged issued release", "IDEMPOTENCY_CONFLICT")
        if path == "/delivery":
            view = {"schema": "handover-local-delivery/1", "issue": None, "decision": None}
            if current is not None:
                view.update(issue=current["issue"], decision=current.get("decision"))
            return view, False
        if path == "/delivery/issue":
            if current is not None:
                return current["issue"], False
            require(all(state["slots"].get(flow, {}).get("active") == pin for flow, pin in self.inputs.items()),
                    "delivery.inputs", "every pinned input is active", "STATE_CONFLICT")
            at = self.clock()
            issue = self.issue_record | {"issuedAt": at, "issuerId": actor,
                                         "deliveryStatus": self.status("prepared", self.archive_sha, "E20-ISSUE", at)}
            state.setdefault("handoverDeliveries", {})[self.key] = {"issue": issue}
            return issue, True
        require(current is not None, "delivery.release", "issued release", "DELIVERY_UNAVAILABLE")
        if path == "/delivery/package":
            return None, False
        prior = current.get("decision")
        if prior is not None:
            require(current["request"] == data, "delivery.response", "same immutable response",
                    "IDEMPOTENCY_CONFLICT")
            return prior, False
        decision = record_e21_response(handover_set=self.release, actor_id=actor, outcome=data["outcome"],
                                       package_sha256=data["packageSha256"], notes=data["notes"],
                                       recorded_at=self.clock())
        pin = digest(canonical(decision))
        status = "rejected" if decision["outcome"] == "rejected" else "accepted"
        evidence = {"requestId": data["requestId"], "response": decision, "sha256": pin,
                    "acceptanceStatus": self.status(status, pin, data["requestId"], decision["recordedAt"])}
        current.update(request=data, decision=evidence)
        return evidence, True

    def status(self, state, pin, request_id, recorded_at):
        return build_e30_status(transfer_id=self.key, request_id=request_id, recipient_id=self.release["recipientId"],
                                status=state, source_sha256=pin, release_id=self.release["releaseId"],
                                baseline_id=self.release["baselineId"], recorded_at=recorded_at)
