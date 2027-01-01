"""Issue a pinned synthetic E20 archive and receive a separate E21 outcome."""

from hashlib import sha256
from html import escape
from http import HTTPStatus
from io import BytesIO
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, quote
from zipfile import BadZipFile, ZipFile
import zlib

from ._wire.package import inspect_package, verify_closure
from ._wire.projection import ID, SHA, _match
from ._wire.transport import safe_path
from ._wire.validation import ContractError, limit, parse, require, utc

from . import delivery_history
from .delivery_view import document_copy, edition_panel, readiness, sender_query
from .decision_server import response
from .delivery_checks import matches_publications, matches_register
from .examples import projection_file
from .register import materialize_register
from .exchange_out import E21_OUTCOMES, build_e30_status, record_e21_response
from .server_receive import reference
from .staging import Envelope, reference_data
from .ui_theme import PAGE_CSP, AUTO_DARK_CSS, display_query, parse_preferences, theme_links, theme_suffix


_ERROR_TEXT = {
    "en": {
        "INVALID_FORM": "Invalid form submission. Check the selected decision and comments.",
        "COMMENT_LENGTH": "Use at most 512 characters for comments.",
        "DIGEST_MISMATCH": "Package digest does not match the pinned handover set.",
        "IDEMPOTENCY_CONFLICT": "A different decision or release was already recorded for this identifier.",
        "STATE_CONFLICT": "Required pinned inputs are not active.",
        "DELIVERY_UNAVAILABLE": "The requested handover release has not been issued yet.",
        "INPUT_LIMIT": "Submission exceeds the allowed size limit.",
        "MEDIA_TYPE": "Unsupported request content type.",
    },
    "ru": {
        "INVALID_FORM": "Неверные данные формы. Проверьте выбранное решение и замечания.",
        "COMMENT_LENGTH": "Сократите замечание до 512 символов.",
        "DIGEST_MISMATCH": "Контрольная сумма пакета не совпадает с закреплённым комплектом.",
        "IDEMPOTENCY_CONFLICT": "Для этого идентификатора уже записано другое решение или выпуск.",
        "STATE_CONFLICT": "Требуемые закреплённые входы не активны.",
        "DELIVERY_UNAVAILABLE": "Запрошенный выпуск комплекта ещё не выдан.",
        "INPUT_LIMIT": "Отправка превышает допустимый размер.",
        "MEDIA_TYPE": "Неподдерживаемый тип содержимого запроса.",
    },
}


DELIVERY_PATHS = {"/delivery", "/delivery/issue", "/delivery/package", "/delivery/response", "/delivery/customer",
                  "/delivery/event", "/delivery/original", "/delivery/dispatch"}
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


def decision_fields(raw, media):
    """Accept only the browser's three text controls, with no files, nesting or extra headers."""
    match = re.fullmatch(r'multipart/form-data;\s*boundary=(?:"([\w.-]{1,70})"|([\w.-]{1,70}))',
                         media, re.ASCII)
    require(match, "customer.form", "form boundary")
    delimiter = b"--" + (match[1] or match[2]).encode("ascii")
    parts = (b"\r\n" + raw).split(b"\r\n" + delimiter)
    require(len(parts) == 5 and not parts[0] and parts[-1] in (b"--", b"--\r\n"),
            "customer.form", "three form fields")
    data = {}
    for part in parts[1:-1]:
        header, separator, value = part.partition(b"\r\n\r\n")
        field = re.fullmatch(rb'\r\nContent-Disposition: form-data; name="(packageSha256|outcome|notes)"', header)
        require(field and separator, "customer.form", "text field")
        key = field[1].decode("ascii")
        require(key not in data, "customer.form", "unique fields")
        data[key] = value.decode("utf-8")
    return data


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


def delivery_error(environ, start_response, status, details):
    if (environ["PATH_INFO"] in ("/delivery/customer", "/delivery/dispatch", "/delivery/package", "/delivery/original")
            and "text/html" in environ.get("HTTP_ACCEPT", "")):
        language, _ = parse_preferences(environ)
        if status == HTTPStatus.FORBIDDEN:
            message = ("Нет доступа к этому комплекту. Проверьте, под какой учётной записью вы вошли."
                       if language == "ru" else "You do not have access to this set. Check the account you signed in with.")
        else:
            message = ("Не удалось открыть эту редакцию. Проверьте доступ и запросите действующий комплект."
                       if language == "ru" else "Cannot open this revision. Check access and request the current set.")
        raw = message.encode()
        start_response(f"{status.value} {status.phrase}", [("Content-Type", "text/plain; charset=utf-8"),
                       ("Cache-Control", "no-store"), ("Content-Length", str(len(raw)))])
        return [raw]
    return response(start_response, status, details)


class DeliveryRoutes:
    """One startup plan per recipient. Customer routes ignore operator selectors."""

    def __init__(self, plans):
        self.plans = {app.release["recipientId"]: app for app in plans}
        require(len(self.plans) == len(plans) and (len(plans) == 1 or all(app.versioned for app in plans)),
                "delivery.plans", "one revision plan per recipient")

    def landing(self, actor, capabilities, query):
        if "delivery-respond" in capabilities and actor in self.plans:
            return "/delivery/customer" + query
        if {"delivery-issue", "delivery-read"}.issubset(capabilities):
            for name, plan in self.plans.items():
                if plan.versioned and name != actor:
                    return "/delivery/dispatch" + query + sender_query(name)
        return "/collab" + query

    def __call__(self, environ, start_response):
        actor = environ.get("REMOTE_USER")
        if not actor:
            return response(start_response, HTTPStatus.UNAUTHORIZED, {"error": "authentication-required"})
        if len(self.plans) == 1:
            app = next(iter(self.plans.values()))
        else:
            path = environ["PATH_INFO"]
            selector = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True).get("recipient", [])
            operator = path in {"/delivery", "/delivery/issue", "/delivery/dispatch"} or (
                path == "/delivery/event" and selector)
            key = actor if not operator else selector[0] if len(selector) == 1 else None
            app = self.plans.get(key)
            if app is None:
                return delivery_error(environ, start_response, HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        if environ["PATH_INFO"] == "/delivery/dispatch":
            environ["handover.addresses"] = tuple(name for name in self.plans if name != actor)
        return app(environ, start_response)


class RegisteredDelivery:
    """The operator supplies a bounded release plan for one training handover set."""

    def __init__(self, plan_path, fixtures, receiver, capabilities, clock):
        root = plan_path.resolve(strict=True).parent
        plan = parse(bounded(plan_path, MAX_MANIFEST))
        self.versioned = type(plan) is dict and plan.get("schema") == "handover-local-delivery/2"
        extras = {"previousPackageSha256", "documents"} if self.versioned else set()
        require(type(plan) is dict and plan.keys() == extras | {"schema", "baselineSha256", "inputs", "archive",
                                                     "archiveSha256", "assessment", "assessmentSha256"}
                and (self.versioned or plan["schema"] == "handover-local-delivery/1") and type(plan["inputs"]) is dict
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
        self.stream = self.release["releaseId"] + "/" + self.release["recipientId"]
        if self.versioned:
            self.key += "/" + self.release["recipientId"]
        self.assessment_sha = plan["assessmentSha256"]
        raw = bounded(local_member(root, plan["assessment"]), MAX_PACKAGE)
        assessment = parse(raw)
        require(digest(raw) == self.assessment_sha and type(assessment) is dict and
                assessment.get("completeUnderProfile") is True and type(assessment.get("scope")) is dict and
                assessment["scope"] == {key: item for key, item in self.release["scope"].items() if key != "synthetic"},
                "delivery.assessment", "pinned complete assessment for release scope")
        self.entries = self.validate_assessment_inputs(assessment, fixtures)
        self.issue_record = {"release": self.release, "inputs": self.inputs, "baselineSha256": self.baseline_sha,
                             "archiveSha256": self.archive_sha, "assessmentSha256": self.assessment_sha,
                             "policySha256": receiver.policy_sha256}
        if self.versioned:
            self.issue_record.update({k: plan[k] for k in extras})
            delivery_history.verify_documents(self.issue_record)

    def read_release(self):
        try:
            with ZipFile(BytesIO(self.archive)) as bundle:
                names = bundle.infolist()
                limit(len(names), MAX_FILES, "delivery.files")
                limit(sum(entry.file_size for entry in names), MAX_PACKAGE, "delivery.bytes")
                require(len({entry.filename.casefold() for entry in names}) == len(names)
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
        projections = {}
        members = {item["path"]: item["sha256"] for item in self.release["files"]}
        for pub in assessment["publications"]:
            require(type(pub) is dict and isinstance(pub.get("flow"), str) and pub["flow"] in INPUTS
                    and pub["flow"] not in projections and pub.get("projectId") == self.receiver.project_id
                    and _match(pub.get("sha256"), SHA), "delivery.assessment.publications", "project input")
            flow = pub["flow"]
            raw = bounded(projection_file(fixtures, flow), MAX_PACKAGE)
            projection = parse(raw)
            require(digest(raw) == pub["sha256"] and type(projection) is dict and
                    projection.get("upstream") == self.inputs[flow], "delivery.assessment.publications",
                    "assessment and startup projection pinned to an active package")
            require(members.get(flow.lower() + ".json") == pub["sha256"], "delivery.files",
                    "original assessed projection in the archive", "DIGEST_MISMATCH")
            if flow in ("E16", "E17"):
                require(all(projection.get(field) == self.inputs[flow][field] for field in ("packageId", "revision")),
                        "delivery.projection", "same source package and revision", "DIGEST_MISMATCH")
            projections[flow] = raw
        require(projections.keys() == INPUTS, "delivery.assessment.publications", "E04/E16/E17")
        return materialize_register(projections["E04"], projections["E16"], projections["E17"])["entries"]

    def check_contents(self, state):
        """Check this exact issue, including on replay and after restoring a database."""
        require(matches_register(self.release["items"], self.entries), "delivery.items",
                "complete assessed register including decisions and evidence", "DIGEST_MISMATCH")
        packets = state.get("handoverStaging", {}).get("packets", {})
        payloads, checked = {}, {}

        def inspect(pin):
            if pin in checked:
                return checked[pin]
            flow = self.receiver.publications.get(pin)
            packed = packets.get(pin.manifest_sha256)
            require(flow is not None and packed is not None, "delivery.publications",
                    "registered original publication", "DIGEST_MISMATCH")
            envelope = Envelope.unpack(packed)
            if flow == "E16" and "data/inspection.json" in envelope.files:
                inspection = getattr(self.receiver, "inspection", None)
                require(inspection is not None and all(reference(self.inputs[k]) == inspection.pins[k] for k in INPUTS),
                        "delivery.inspection", "registered inspection and exact model", "ACCESS_DENIED")
            package = inspect_package(envelope.manifest, envelope.files, project_id=self.receiver.project_id,
                                      purpose=flow, training=True, expected_scope=self.receiver.scope,
                                      expected_manifest_sha256=pin.manifest_sha256)
            require(package.reference == pin and package.synthetic and not package.partial
                    and parse(envelope.manifest)["scope"] == self.receiver.scope, "delivery.publications",
                    "exact complete publication in this scope", "DIGEST_MISMATCH")
            checked[pin] = package
            if flow in ("E16", "E17"):
                payloads[pin] = parse(envelope.files["data/payload.json"])
            return package

        try:
            pins = {flow: reference(row) for flow, row in self.inputs.items()}
            for pin in pins.values():
                verify_closure(inspect(pin), inspect, training=True)
            require(pins["E04"] in checked[pins["E16"]].inputs, "delivery.E16.inputs",
                    "agreed values under the assessed standard", "DIGEST_MISMATCH")
            require(matches_publications(self.entries, payloads[pins["E16"]], payloads[pins["E17"]]),
                    "delivery.publications", "agreed values, links and model bindings", "DIGEST_MISMATCH")
        except ContractError:
            raise
        except (TypeError, ValueError, KeyError, AttributeError, RecursionError) as error:
            raise ContractError("DIGEST_MISMATCH", "delivery.publications", "intact staged bytes") from error

    def __call__(self, environ, start_response):
        actor = environ.get("REMOTE_USER")
        if not actor:
            return response(start_response, HTTPStatus.UNAUTHORIZED, {"error": "authentication-required"})
        path, method = environ["PATH_INFO"], environ.get("REQUEST_METHOD")
        if path in {"/delivery/event", "/delivery/original", "/delivery/dispatch"} and not self.versioned:
            return response(start_response, HTTPStatus.NOT_FOUND, {"error": "unavailable"})
        capability = {"/delivery/dispatch": "delivery-issue",
                      "/delivery/event": "delivery-respond" if actor == self.release["recipientId"] else "delivery-issue",
                      "/delivery/original": "delivery-respond", "/delivery": "delivery-read", "/delivery/issue": "delivery-issue",
                      "/delivery/package": "delivery-respond", "/delivery/response": "delivery-respond",
                      "/delivery/customer": "delivery-respond"}[path]
        customer = capability == "delivery-respond"
        permissions = self.capabilities(actor)
        if (capability not in permissions or (customer and actor != self.release["recipientId"])
                or (path == "/delivery/dispatch" and ("delivery-read" not in permissions
                    or actor == self.release["recipientId"]))):
            return delivery_error(environ, start_response, HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        expected_method = "POST" if path in ("/delivery/issue", "/delivery/response", "/delivery/event") else "GET"
        if path not in {"/delivery/customer", "/delivery/dispatch"} and method != expected_method:
            return response(start_response, HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method-not-allowed"})
        try:
            if path in {"/delivery/customer", "/delivery/dispatch"}:
                return self.customer_page(environ, start_response, actor, method)
            data = self.read_request(environ, path) if method == "POST" else None
            args = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True)
            readable = path in {"/delivery/package", "/delivery/original"} and "documents" in args
            if readable:
                selected = args.pop("documents")
                languages = args.pop("lang", [])
                require(args.pop("theme", []) in ([], ["light"], ["dark"], ["auto"])
                        and args.pop("ui", []) in ([], ["atlas"], ["eims"], ["studio"]),
                        "delivery.preferences", "valid display preferences")
                require(len(selected) == 1 and _match(selected[0], SHA) and languages in (["en"], ["ru"])
                        and (path == "/delivery/original" or not args),
                        "delivery.download", "one edition and language")
            if path == "/delivery/original":
                require(args.keys() == {"package"} and len(args["package"]) == 1
                        and _match(args["package"][0], SHA), "delivery.original", "one package checksum")
                data = args["package"][0]
            if readable:
                require(selected[0] == (data or self.release["packageSha256"]), "delivery.download",
                        "requested edition", "STALE_REVISION")
            result = self.receiver.store.transact(self.receiver.project_id, "Handover",
                                                  lambda state: self.operation(state, path, actor, data))
        except ContractError as error:
            status = {"ACCESS_DENIED": HTTPStatus.FORBIDDEN, "STALE_REVISION": HTTPStatus.CONFLICT,
                      "DELIVERY_UNAVAILABLE": HTTPStatus.NOT_FOUND, "STATE_CONFLICT": HTTPStatus.CONFLICT,
                      "IDEMPOTENCY_CONFLICT": HTTPStatus.CONFLICT, "DIGEST_MISMATCH": HTTPStatus.CONFLICT,
                      "INPUT_LIMIT": HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                      "MEDIA_TYPE": HTTPStatus.UNSUPPORTED_MEDIA_TYPE}.get(error.code, HTTPStatus.BAD_REQUEST)
            return delivery_error(environ, start_response, status, {"error": error.code, "location": error.locator})
        if path in {"/delivery/package", "/delivery/original"}:
            archive = result if self.versioned else self.archive
            disposition = 'attachment; filename="Handover-set.zip"'
            if readable:
                ru = languages == ["ru"]
                with ZipFile(BytesIO(archive)) as source:
                    edition = parse(source.read("E20.json"))
                archive = document_copy(archive, edition, ru)
                filename = "Комплект документов.zip" if ru else "Handover documents.zip"
                disposition = "attachment; filename=\"Handover documents.zip\"; filename*=UTF-8''" + quote(filename)
            start_response("200 OK", [("Content-Type", "application/zip"), ("Content-Length", str(len(archive))),
                                      ("Content-Disposition", disposition),
                                      ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")])
            return [archive]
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
        if path == "/delivery/event":
            delivery_history.validate_event(data)
            require(data["packageSha256"] == self.release["packageSha256"], "delivery.event",
                    "current package", "DIGEST_MISMATCH")
            return data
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
        page = environ["PATH_INFO"]
        sender = page == "/delivery/dispatch"
        suffix = sender_query(self.release["recipientId"]) if sender else ""
        requested = parse_qs(environ.get("QUERY_STRING",""), keep_blank_values=True).get("readiness")
        if requested is not None:
            require(method == "GET" and self.versioned and len(requested) == 1 and _match(requested[0], SHA),
                    "delivery.review", "one current document review")
        if method not in ("GET", "POST"):
            return response(start_response, HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method-not-allowed"})
        error = None
        draft_outcome = draft_notes = ""
        if method == "POST":
            try:
                media = environ.get("CONTENT_TYPE", "")
                if not sender and media.split(";", 1)[0] == "multipart/form-data":
                    # UTF-8 text fits in the existing 4096-byte request, even for 512 four-byte characters.
                    data = decision_fields(self.request_bytes(environ, "multipart/form-data"), media)
                else:
                    raw = self.request_bytes(environ, "application/x-www-form-urlencoded")
                    fields = parse_qs(raw.decode("ascii"), keep_blank_values=True, strict_parsing=True,
                                      max_num_fields=3, errors="strict")
                    require(all(len(values) == 1 for values in fields.values()), "customer.form", "unique fields")
                    data = {key: row[0] for key, row in fields.items()}
                if sender and data.get("issue") == "confirm":
                    path = "/delivery/issue"
                    del data["issue"]
                elif self.versioned and "event" in data:
                    require("requestId" not in data, "customer.form")
                    path = "/delivery/event"
                    data["requestId"] = "review-" + digest(canonical(data))
                else:
                    require(not sender and data.keys() == {"packageSha256", "outcome", "notes"},
                            "customer.form", "exact form fields")
                    path = "/delivery/response"
                    data["requestId"] = "E21-FORM-" + self.release["packageSha256"][:16]
                    notes = data["notes"].replace("\r\n", "\n")
                    if data["packageSha256"] == self.release["packageSha256"]:
                        draft_notes = notes
                        draft_outcome = data["outcome"]
                    require(len(notes.strip()) <= 512, "customer.notes", "at most 512 characters", "COMMENT_LENGTH")
                    data["notes"] = [notes.strip()] if notes.strip() else []
                self.validate_request(data, path)
                self.receiver.store.transact(self.receiver.project_id, "Handover", lambda state: self.operation(
                    state, path, actor, data))
                start_response("303 See Other", [("Location", page + display_query(environ) + suffix),
                                                  ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                                                  ("Content-Length", "0")])
                return [b""]
            except ValueError as problem:
                error = problem.code if isinstance(problem, ContractError) else "INVALID_FORM"
        view = self.receiver.store.transact(self.receiver.project_id, "Handover",
                                            lambda state: self.operation(state, "/delivery", actor, None))
        ru = language == "ru"
        if requested is not None:
            require(view["issue"] and not view["withdrawn"], "delivery.review", "live set", "DELIVERY_UNAVAILABLE")
            _, report = readiness(view, ru)
            require(requested == [sha256(report).hexdigest()], "delivery.review", "current review", "STALE_REVISION")
            needs = {"delivery-read","delivery-issue"} if sender else {"delivery-respond"}
            require(needs.issubset(self.capabilities(actor)), "delivery.review", "current access", "ACCESS_DENIED")
            filename = "Ведомость проверки.html" if ru else "Document review.html"
            attachment = "attachment; filename=\"Document review.html\"; filename*=UTF-8" + chr(39)*2 + quote(filename)
            start_response("200 OK", [("Content-Type","text/html; charset=utf-8"),("Content-Length",str(len(report))),
                ("Content-Disposition",attachment),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff"),
                ("Referrer-Policy","no-referrer")])
            return [report]
        title = "Приёмка комплекта" if ru else "Handover set acceptance"
        if sender:
            title = "Журнал выдачи" if ru else "Delivery log"
        labels = {"accepted": "Принято" if ru else "Accepted",
                  "accepted_with_comments": "Принято с замечаниями" if ru else "Accepted with comments",
                  "rejected": "Отклонено" if ru else "Rejected"}
        tparam = theme_suffix(theme)
        action = f"{page}?lang={language}{tparam}{suffix}"
        package_sha = escape(self.release["packageSha256"])
        verification = "Контрольная сумма комплекта" if ru else "Handover set checksum"
        decision_hash = "Контрольная сумма решения" if ru else "Decision checksum"
        display_name = self.release["releaseId"]
        if display_name == "COHERENT-E20":
            display_name = "Учебная выдача" if ru else "Training issue"
        body = (f'<h1>{title}</h1><p>{escape(display_name)} / {escape(self.release["releaseRevision"])}</p>'
                f'<details><summary>{verification}</summary><code>{package_sha}</code></details>')
        if sender:
            selected = self.release["recipientId"]
            heading = "Выберите адресата" if ru else "Select recipient"
            body += f'<nav class="controls" aria-label="{heading}">{heading} · '
            for name in environ.get("handover.addresses", (selected,)):
                href = page + display_query(environ) + sender_query(name)
                body += (f'<strong aria-current="page">{escape(name)}</strong>' if name == selected
                         else f'<a href="{escape(href)}">{escape(name)}</a>')
            body += '</nav>'
        if view["issue"] is None:
            body += "<p>" + ("Комплект ожидает выдачи." if ru else "The handover set awaits issue.") + "</p>"
            if sender:
                label = "Выдать комплект" if ru else "Issue handover set"
                body += "<ul>" + "".join(
                    f'<li>{escape(doc["path"])} · {escape(doc["objectId"])} · {escape(doc["obligation"])} · '
                    f'{escape(doc["dueAt"])}</li>' for doc in self.issue_record["documents"]) + "</ul>"
                body += (f'<form method="post" action="{escape(action)}">'
                         f'<input type="hidden" name="packageSha256" value="{package_sha}">'
                         f'<button name="issue" value="confirm">{label}</button></form>')
        else:
            if self.versioned:
                body += edition_panel(view, action, ru, sender=sender)
            if not sender and not view.get("withdrawn"):
                link = f"/delivery/package?documents={package_sha}&amp;lang={language}"
                caption = "Скачать документы с описью" if ru else "Download documents and contents"
                if not self.versioned and len(self.release["files"]) == len(INPUTS):
                    caption = "Скачать опись" if ru else "Download contents"
                body += f'<p><a class="download-link" href="{link}">{caption}</a></p>'
            if view["decision"] is not None:
                decision = view["decision"]
                body += (f'<h2>{labels[decision["response"]["outcome"]]}</h2>'
                         f'<details><summary>{decision_hash}</summary><code>{decision["sha256"]}</code></details>')
                notes = decision["response"]["notes"]
                if notes:
                    body += "<ul>" + "".join(f"<li>{escape(note)}</li>" for note in notes) + "</ul>"
            elif not sender and not view.get("withdrawn"):
                prompt = "Выберите решение" if ru else "Choose a decision"
                selected = "" if draft_outcome in labels else " selected"
                options = f'<option value=""{selected} disabled>{prompt}</option>' + "".join(
                    f'<option value="{value}"{" selected" if value == draft_outcome else ""}>{label}</option>'
                    for value, label in labels.items())
                # Browsers count UTF-16 code units. Allow room for surrogate pairs and let the
                # server count Unicode characters, returning the complete draft on a length error.
                hint = "Замечания (до 512 символов)" if ru else "Comments (up to 512 characters)"
                body += (f'<form method="post" action="{action}" enctype="multipart/form-data">'
                         f'<input type="hidden" name="packageSha256" value="{package_sha}">'
                         + ('<label>Решение' if ru else '<label>Decision') + f'<select name="outcome" required>{options}</select></label>'
                         + f'<label>{hint}<textarea name="notes" maxlength="1024">\n{escape(draft_notes)}</textarea></label>'
                         + ('<button>Записать решение</button>' if ru else '<button>Record decision</button>') + '</form>')
        if error:
            message = _ERROR_TEXT[language].get(error, _ERROR_TEXT[language]["INVALID_FORM"])
            if self.versioned and error == "STATE_CONFLICT":
                message = ("Проверьте решения по документам. Для приёмки с условиями укажите замечания." if ru else
                           "Check the document decisions. For conditional acceptance, add comments.")
            body = f'<p role="alert">{escape(message)}</p>' + body
        notice = "Учебный комплект · синтетические данные" if ru else "Training handover · synthetic data"
        other_lang = "en" if ru else "ru"
        lang_label = "EN" if ru else "RU"
        skip_label = "Перейти к содержимому" if ru else "Skip to main content"
        prefs_label = "Настройки" if ru else "Preferences"
        signout_label = "Выйти" if ru else "Sign out"
        lang_href = f"{page}?lang={other_lang}{tparam}{suffix}"
        theme_nav = theme_links(page, language, theme, suffix=suffix)
        tokens = (Path(__file__).with_name("portable") / "tokens.css").read_text(encoding="utf-8")
        html = (
            f'<!doctype html><html lang="{language}" data-theme="{theme}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>'
            f'<style>{tokens}{AUTO_DARK_CSS}'
            '*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.5 var(--sans)}'
            '.skip-link{position:absolute;left:-9999px;top:0;background:var(--accent);color:var(--on);padding:8px 12px;z-index:10}'
            '.skip-link:focus{left:12px;top:12px}'
            'header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;'
            'padding:12px clamp(16px,4vw,48px);background:var(--surface);border-bottom:1px solid var(--line)}'
            '.controls{display:flex;flex-wrap:wrap;gap:10px;align-items:center}'
            '.controls a{display:inline-flex;align-items:center;min-height:36px;padding:6px 10px;'
            'border:1px solid var(--rule);border-radius:var(--radius);color:var(--link);text-decoration:none;background:var(--surface)}'
            '.controls a:hover{background:var(--wash)}'
            '.signout-form{margin:0}.signout-btn{min-height:36px;padding:6px 12px;background:var(--surface);color:var(--ink);border:1px solid var(--rule);border-radius:var(--radius);cursor:pointer}'
            '.signout-btn:hover{background:var(--wash)}'
            'main{max-width:54rem;margin:28px auto;padding:24px;background:var(--surface);border:1px solid var(--line);border-top:3px solid var(--accent)}'
            '.stamp{display:inline-block;border:1px solid var(--active);color:var(--active);padding:4px 9px;font-size:.82rem;font-weight:600}'
            'h1,h2{font-family:var(--serif);font-weight:400;line-height:1.15}code{font-family:var(--mono);overflow-wrap:anywhere}'
            'article:target,#readiness:target{outline:2px solid var(--link);outline-offset:3px}'
            '#readiness,article{overflow-wrap:anywhere}#readiness a,.review-download{display:inline-block;padding:7px 0}'
            'a{color:var(--link)}.download-link{display:inline-flex;align-items:center;min-height:36px;padding:4px 0}'
            'label{display:grid;gap:4px;margin:12px 0;color:var(--muted)}'
            'select,textarea,button{font:inherit;color:var(--ink);background:var(--surface);border:1px solid var(--rule);'
            'border-radius:var(--radius);min-height:var(--control);padding:7px 10px}'
            'textarea{width:min(38rem,100%);min-height:6rem}'
            'main{overflow-wrap:anywhere}main select,main textarea{max-width:100%;min-width:0}'
            'article{border-top:1px solid var(--rule);padding:8px 0 16px}article h3{margin:.5em 0}'
            '@media print{form,.download-link,details{display:none}article,li{break-inside:avoid}}'
            'main button{cursor:pointer;background:var(--accent);color:var(--on);border-color:var(--accent)}'
            'main button:hover{text-decoration:underline}[role=alert]{color:var(--bad);background:var(--badbg);padding:8px 10px}'
            ':focus-visible{outline:3px solid var(--focus);outline-offset:2px}'
            '@media (pointer:coarse){.controls a,.signout-btn,.download-link{min-height:44px}}'
            '@media (max-width:430px){header{padding:10px 12px}main{margin:12px;padding:16px}}'
            '@media print{:root,:root[data-theme=dark],:root[data-theme=auto]{color-scheme:light;--paper:#fff;--surface:#fff;--ink:#132c28;--muted:#3e534b;--line:#aabeb4;--rule:#476059;--accent:#124f43;--active:#8a3118}'
            'header,.skip-link{display:none}main{margin:0;padding:0;border:0}body{background:#fff}}'
            '@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}'
            f'</style></head><body><a class="skip-link" href="#main-content">{skip_label}</a>'
            f'<header><strong>EDWall · Handover</strong><nav class="controls" aria-label="{prefs_label}">'
            f'<a data-language href="{lang_href}">{lang_label}</a><span class="theme-links">{theme_nav}</span>'
            f'<form class="signout-form" method="post" action="/logout"><button class="signout-btn" type="submit">{signout_label}</button></form></nav></header>'
            f'<main id="main-content"><p class="stamp">{notice}</p>{body}</main></body></html>'
        ).encode()
        start_response("400 Bad Request" if error else "200 OK",
                       [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(html))),
                        ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                        ("Referrer-Policy", "same-origin"),
                        ("Content-Security-Policy", "connect-src 'self'; " + PAGE_CSP)])
        return [html]

    def response_evidence(self, data, recorded_at):
        """Build E21 and E30 from the authenticated recipient's exact request."""
        decision = record_e21_response(handover_set=self.release, actor_id=self.release["recipientId"],
                                       outcome=data["outcome"], package_sha256=data["packageSha256"],
                                       notes=data["notes"], recorded_at=recorded_at)
        pin = digest(canonical(decision))
        status = "rejected" if decision["outcome"] == "rejected" else "accepted"
        return {"requestId": data["requestId"], "response": decision, "sha256": pin,
                "acceptanceStatus": self.status(status, pin, data["requestId"], recorded_at)}

    def check_history(self, current):
        """Validate stored evidence before displaying it or returning an idempotent replay."""
        try:
            require(type(current) is dict and current.keys() in ({"issue"}, {"issue", "request", "decision"}),
                    "delivery.history", "one issue and an optional complete response")
            issue = current["issue"]
            issued_at, issuer = issue["issuedAt"], issue["issuerId"]
            utc(issued_at, "delivery.issuedAt")
            require(isinstance(issuer, str) and issuer.strip() and len(issuer) <= 80,
                    "delivery.issuerId", "recorded issuer")
            expected = self.issue_record | {
                "issuedAt": issued_at, "issuerId": issuer,
                "deliveryStatus": self.status("prepared", self.archive_sha, "E20-ISSUE", issued_at),
            }
            require(canonical(issue) == canonical(expected), "delivery.issue", "pinned release and prepared status")
            if "decision" in current:
                request = self.validate_request(current["request"], "/delivery/response")
                decision = current["decision"]
                recorded_at = decision["response"]["recordedAt"]
                utc(recorded_at, "delivery.recordedAt")
                # The rehearsal clock can reset at restart. Match the exact E21/E30 timestamp.
                require(decision == self.response_evidence(request, recorded_at),
                        "delivery.decision", "matching request, E21 response, digest and E30 status")
        except (TypeError, ValueError, KeyError, RecursionError) as error:
            raise ContractError("DIGEST_MISMATCH", "delivery.history", "consistent issued evidence") from error

    def prepare(self, state, actor):
        require(all(state["slots"].get(flow, {}).get("active") == pin for flow, pin in self.inputs.items()),
                "delivery.inputs", "every pinned input is active", "STATE_CONFLICT")
        self.check_contents(state)
        if getattr(self.receiver, "inspection", None) is not None:
            inspection = self.receiver.inspection
            packets = state["handoverStaging"]["packets"]
            originals = {flow: Envelope.unpack(packets[pin.manifest_sha256])
                         for flow, pin in inspection.pins.items()}
            verified = {flow: inspect_package(env.manifest, env.files, project_id=self.receiver.project_id,
                         purpose=flow, training=True, expected_scope=self.receiver.scope,
                         expected_manifest_sha256=inspection.pins[flow].manifest_sha256)
                        for flow, env in originals.items()}
            inspection.assess(verified, originals, actor, state["slots"])
        at = self.clock()
        utc(at, "delivery.issuedAt")
        issue = self.issue_record | {"issuedAt": at, "issuerId": actor,
                                     "deliveryStatus": self.status("prepared", self.archive_sha, "E20-ISSUE", at)}
        return issue

    def operation(self, state, path, actor, data):
        if self.versioned:
            return delivery_history.operation(self, state, path, actor, data)
        require(self.stream not in state.get("handoverEditions", {}), "delivery.plan",
                "current recipient plan", "STALE_REVISION")
        deliveries = state.get("handoverDeliveries", {})
        require(type(deliveries) is dict, "delivery.history", "stored delivery ledger", "DIGEST_MISMATCH")
        current = deliveries.get(self.key)
        if self.key in deliveries:
            if isinstance(current, dict) and isinstance(current.get("issue"), dict):
                require(all(current["issue"].get(key) == value for key, value in self.issue_record.items()),
                        "delivery.plan", "unchanged issued release", "IDEMPOTENCY_CONFLICT")
            self.check_history(current)
            self.check_contents(state)
        if path == "/delivery":
            view = {"schema": "handover-local-delivery/1", "issue": None, "decision": None}
            if current is not None:
                view.update(issue=current["issue"], decision=current.get("decision"))
            return view, False
        if path == "/delivery/issue":
            if current is not None:
                return current["issue"], False
            issue = self.prepare(state, actor)
            state.setdefault("handoverDeliveries", {})[self.key] = {"issue": issue}
            return issue, True
        require(current is not None, "delivery.release", "issued release", "DELIVERY_UNAVAILABLE")
        if path == "/delivery/package":
            return None, False
        require(actor == self.release["recipientId"], "delivery.recipient", "registered recipient", "ACCESS_DENIED")
        prior = current.get("decision")
        if prior is not None:
            require(current["request"] == data, "delivery.response", "same immutable response",
                    "IDEMPOTENCY_CONFLICT")
            return prior, False
        recorded_at = self.clock()
        utc(recorded_at, "delivery.recordedAt")
        evidence = self.response_evidence(data, recorded_at)
        current.update(request=data, decision=evidence)
        return evidence, True

    def status(self, state, pin, request_id, recorded_at):
        return build_e30_status(transfer_id=self.key, request_id=request_id, recipient_id=self.release["recipientId"],
                                status=state, source_sha256=pin, release_id=self.release["releaseId"],
                                baseline_id=self.release["baselineId"], recorded_at=recorded_at)
