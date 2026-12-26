"""Authenticated loopback receiver for registered synthetic publications."""

from hashlib import sha256
from http import HTTPStatus

from edwall_contracts.package import PackageReference
from edwall_contracts.projection import ID, SHA, _match
from tectum.contracts.validation import ContractError, limit, parse, require

from .activation import Activation
from .decision_server import response
from .server_transfer import ERROR_STATUS, REFERENCE_FIELDS, REQUEST_FIELDS
from .staging import Envelope, Staging


ROUTES = {"/receive": "stage", "/receive/status": "status",
          "/receive/preview": "preview", "/receive/activate": "activate"}
CAPABILITY = {"stage": "receive-stage", "status": "receive-read",
              "preview": "receive-read", "activate": "receive-activate"}
PUBLICATIONS = {
    "E04": ("standard", "edwall-standard"), "E11": ("observations", "edwall-audit"),
    "E16": ("validated", "edwall-audit"), "E17": ("model-release", "edwall-3d"),
}
MAX_REQUEST = 8 * 1024 * 1024
MAX_PARENT_COUNT = 128


def reference(fields):
    require(type(fields) is dict and fields.keys() == set(REFERENCE_FIELDS),
            "reference", "exact reference fields")
    for key in REFERENCE_FIELDS[:-1]:
        require(_match(fields[key], ID), f"reference.{key}", "identifier")
    require(_match(fields["manifestSha256"], SHA), "reference.manifestSha256", "SHA-256")
    return PackageReference(*(fields[key] for key in REFERENCE_FIELDS))


def unpack(value):
    require(type(value) is dict and value.keys() == {"manifest", "files"}
            and isinstance(value["manifest"], str) and type(value["files"]) is dict
            and all(isinstance(raw, str) for raw in value["files"].values()), "envelope", "encoded package")
    try:
        return Envelope.unpack(value)
    except ValueError as error:
        raise ContractError(locator="envelope", expected="valid base64 members") from error


class RegisteredReceiver:
    def __init__(self, database, *, policy_path, project_id, capabilities, clock):
        with policy_path.open("rb") as file:
            raw = file.read(256 * 1024 + 1)
        limit(len(raw), 256 * 1024, "policy")
        policy = parse(raw)
        require(type(policy) is dict and policy.keys() == {"schema", "projectId", "scope", "publications"}
                and policy["schema"] == "handover-local-receive/1" and policy["projectId"] == project_id
                and isinstance(policy["scope"], str) and bool(policy["scope"].strip())
                and type(policy["publications"]) is list and bool(policy["publications"]),
                "policy", "registered synthetic publications for the startup project")
        self.project_id = project_id
        self.scope = policy["scope"]
        self.policy_sha256 = sha256(raw).hexdigest()
        self.capabilities = capabilities
        self.publications = {}
        identities = set()
        for item in policy["publications"]:
            require(type(item) is dict and item.keys() == {"reference", "purpose"}
                    and isinstance(item["purpose"], str) and item["purpose"] in PUBLICATIONS,
                    "policy.publications", "registered publication")
            pin = reference(item["reference"])
            purpose = item["purpose"]
            require(pin.project_id == project_id and pin.kind == PUBLICATIONS[purpose][0]
                    and pin.identity not in identities, "policy.publications", "unique project publication")
            identities.add(pin.identity)
            self.publications[pin] = purpose
        stage = Staging(database, authorize=self.authorize, clock=clock, permits_reference=self.permits_reference,
                        scope=self.scope)
        self.store = stage.store
        control = Activation(database, authorize=self.authorize, clock=clock, permits_reference=self.permits_reference,
                             scope=self.scope)
        self.operations = {"stage": stage.stage, "status": control.resume,
                           "preview": control.preview, "activate": control.activate}

    def permits_reference(self, pin, purpose):
        return self.publications.get(pin) == purpose

    def authorize(self, actor, operation, project, purpose, scope, producer):
        if ((project, scope) != (self.project_id, self.scope) or purpose not in PUBLICATIONS
                or producer != PUBLICATIONS[purpose][1]):
            return False
        caps = self.capabilities(actor)
        required = {"publish": {"receive-stage"}, "activate": {"receive-activate"},
                    "read": {"receive-read", "receive-stage", "receive-activate"}}
        return bool(required[operation].intersection(caps))

    def __call__(self, environ, start_response, action):
        actor = environ.get("REMOTE_USER")
        if not actor:
            return response(start_response, HTTPStatus.UNAUTHORIZED, {"error": "authentication-required"})
        if CAPABILITY[action] not in self.capabilities(actor):
            return response(start_response, HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        if action in ("stage", "status") and environ.get("REQUEST_METHOD") == "GET":
            return response(start_response, HTTPStatus.OK,
                            {"schema": "handover-local-receive/1", "projectId": self.project_id,
                             "scope": self.scope, "policySha256": self.policy_sha256, "syntheticOnly": True})
        if environ.get("REQUEST_METHOD") != "POST":
            return response(start_response, HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method-not-allowed"})
        if environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower() != "application/json":
            return response(start_response, HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "json-required"})
        try:
            args = self.read_request(environ, action)
            result = self.operations[action](actor=actor, **args)
        except ContractError as error:
            code = {"DIGEST_MISMATCH": HTTPStatus.CONFLICT, "INPUT_LIMIT": HTTPStatus.REQUEST_ENTITY_TOO_LARGE}
            status = code.get(error.code, ERROR_STATUS.get(error.code, HTTPStatus.BAD_REQUEST))
            return response(start_response, status, {"error": error.code, "location": error.locator})
        return response(start_response, HTTPStatus.OK, result)

    def read_request(self, environ, action):
        length = environ.get("CONTENT_LENGTH", "")
        require(length.isascii() and length.isdecimal() and len(length) <= 10,
                "request.length", "decimal content length")
        size = int(length)
        require(size > 0, "request.length", "positive content length")
        limit(size, MAX_REQUEST, "request.length")
        if action != "stage":
            limit(size, 4096, "request.length")
        raw = environ["wsgi.input"].read(size)
        require(len(raw) == size, "request.length", "complete body")
        body = parse(raw)
        fields = REQUEST_FIELDS[action]
        keys = {"reference", "purpose", "transferId", *fields}
        if action == "stage":
            keys |= {"envelope", "parents"}
        require(type(body) is dict and body.keys() == keys, "request", "exact operation fields")
        pin = reference(body["reference"])
        purpose = body["purpose"]
        require(isinstance(purpose, str) and purpose != "E11" and self.permits_reference(pin, purpose),
                "reference", "registered Handover input", "ACCESS_DENIED")
        require(_match(body["transferId"], ID), "transferId", "identifier")
        args = dict(expected=pin, purpose=purpose, transfer_id=body["transferId"],
                    **{name: body[key] for key, name in fields.items()})
        if action == "stage":
            require(type(body["parents"]) is list, "parents", "array")
            limit(len(body["parents"]), MAX_PARENT_COUNT, "parents")
            parents = {}
            for parent in body["parents"]:
                require(type(parent) is dict and parent.keys() == {"reference", "envelope"},
                        "parents", "reference and envelope")
                ref = reference(parent["reference"])
                require(ref != pin and ref not in parents, "parents", "unique parent reference")
                require(ref in self.publications, "parents", "registered parent reference", "ACCESS_DENIED")
                parents[ref] = unpack(parent["envelope"])
            args.update(envelope=unpack(body["envelope"]), parents=parents)
        return args
