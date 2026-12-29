"""Serve the bundled synthetic CT-3 scenario through the local Server."""

from hashlib import sha256
from http import HTTPStatus
import json

from edwall_contracts.package import PackageReference
from edwall_contracts.projection import ID, _match
from tectum.contracts.validation import ContractError, parse

from .activation import Activation
from .decision_server import response
from .staging import Envelope, Staging


FIXTURE_SHA256 = "bc4b0c7107c0de17201ce962ab7e70f6921e51fa1f4fe9e37e171f895ed1c76b"
REFERENCE_FIELDS = ("projectId", "packageId", "revision", "kind", "manifestSha256")
REQUEST_FIELDS = {
    "stage": {"requestId": "request_id"},
    "status": {},
    "preview": {},
    "activate": {"expectedGeneration": "expected_generation", "requestId": "request_id",
                 "idempotencyKey": "idempotency_key"},
}
ERROR_STATUS = {
    "ACCESS_DENIED": HTTPStatus.FORBIDDEN,
    "REVISION_UNAVAILABLE": HTTPStatus.NOT_FOUND,
    "STALE_REVISION": HTTPStatus.CONFLICT,
    "STATE_CONFLICT": HTTPStatus.CONFLICT,
    "IDEMPOTENCY_CONFLICT": HTTPStatus.CONFLICT,
}


class TransferRehearsal:
    """Expose staging and activation for two fixed E17 candidates."""

    def __init__(self, database, fixture, permissions, clock):
        raw = fixture.read_bytes()
        if sha256(raw).hexdigest() != FIXTURE_SHA256:
            raise ValueError("CT-3 rehearsal fixture digest mismatch.")
        data = json.loads(raw)
        self.candidates = {ref["revision"]: self.reference(ref) for ref in data["candidates"]}
        packets = {digest: Envelope.unpack(packet) for digest, packet in data["packets"].items()}
        self.envelopes = {ref: packets.pop(ref.manifest_sha256) for ref in self.candidates.values()}
        self.parents = {}
        for digest, packet in packets.items():
            manifest = parse(packet.manifest)
            ref = self.reference({**manifest, "manifestSha256": digest})
            self.parents[ref] = packet
        self.actions_for = permissions if callable(permissions) else lambda actor: permissions.get(actor, ())
        staging = Staging(database, authorize=self.authorize, clock=clock)
        activation = Activation(database, authorize=self.authorize, clock=clock)
        self.operations = {"stage": staging.stage, "status": activation.resume,
                           "preview": activation.preview, "activate": activation.activate}

    @staticmethod
    def reference(fields):
        return PackageReference(*(fields[key] for key in REFERENCE_FIELDS))

    def authorize(self, actor, operation, project, purpose, scope, producer):
        permissions = self.actions_for(actor)
        if not permissions or (project, scope) != (
            self.candidates["R1"].project_id, "HO-CT3-TEST",
        ):
            return False
        profile = purpose, producer
        if profile == ("E17", "edwall-3d"):
            # CT-3 checks visibility of the current active reference during activation.
            allowed = {"publish": {"stage"}, "read": {"status", "activate"}, "activate": {"activate"}}
            return bool(allowed.get(operation, set()).intersection(permissions))
        return operation == "read" and profile in {
            ("E04", "edwall-standard"), ("E11", "edwall-audit"), ("E16", "edwall-audit"),
        }

    def __call__(self, environ, start_response, action):
        actor = environ.get("REMOTE_USER")
        if not actor:
            return response(start_response, HTTPStatus.UNAUTHORIZED, {"error": "authentication-required"})
        if action not in self.actions_for(actor):
            return response(start_response, HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        if environ.get("REQUEST_METHOD") != "POST":
            return response(start_response, HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method-not-allowed"})
        content_type = environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            return response(start_response, HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "json-required"})
        try:
            expected, arguments = self.read_request(environ, action)
        except ValueError:
            return response(start_response, HTTPStatus.BAD_REQUEST, {"error": "invalid-submission"})
        if action == "stage":
            arguments.update(envelope=self.envelopes[expected], parents=self.parents)
        try:
            result = self.operations[action](expected=expected, purpose="E17", actor=actor, **arguments)
        except ContractError as error:
            return response(start_response, ERROR_STATUS.get(error.code, HTTPStatus.UNPROCESSABLE_ENTITY),
                            {"error": error.code, "location": error.locator})
        return response(start_response, HTTPStatus.OK, result)

    def read_request(self, environ, action):
        size = int(environ.get("CONTENT_LENGTH", "0") or "0")
        if not 0 < size <= 4096:
            raise ValueError("Invalid submission length.")
        raw = environ["wsgi.input"].read(size)
        if len(raw) != size:
            raise ValueError("Incomplete submission.")
        body = parse(raw)
        keys = REQUEST_FIELDS[action]
        if not isinstance(body, dict) or body.keys() != {"revision", "transferId", *keys}:
            raise ValueError("Invalid submission fields.")
        revision = body["revision"]
        if not isinstance(revision, str) or revision not in self.candidates:
            raise ValueError("Unknown fixture revision.")
        if not _match(body["transferId"], ID):
            raise ValueError("Invalid transfer ID.")
        return self.candidates[revision], {
            "transfer_id": body["transferId"], **{name: body[key] for key, name in keys.items()},
        }
