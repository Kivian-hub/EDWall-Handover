"""Local Handover staging over the pinned CT-3 synthetic profiles."""

from base64 import b64decode, b64encode
from collections.abc import Mapping
from dataclasses import dataclass

from edwall_contracts.package import MAX_MANIFEST, PackageReference, inspect_package, verify_closure
from edwall_contracts.projection import ID, _match
from edwall_contracts.transfer import SQLiteTransferStore, VERSION, execute
from tectum.contracts.validation import limit, parse, require, utc


PURPOSES = ("E04", "E16", "E17")


@dataclass(frozen=True)
class Envelope:
    manifest: bytes
    files: Mapping[str, bytes]

    def pack(self):
        return {"manifest": b64encode(self.manifest).decode("ascii"),
                "files": {path: b64encode(raw).decode("ascii") for path, raw in self.files.items()}}

    @classmethod
    def unpack(cls, packed):
        return cls(b64decode(packed["manifest"], validate=True),
                   {path: b64decode(raw, validate=True) for path, raw in packed["files"].items()})


def reference_data(ref):
    return dict(projectId=ref.project_id, packageId=ref.package_id, revision=ref.revision,
                kind=ref.kind, manifestSha256=ref.manifest_sha256)


class BoundTransaction:
    """Invoke CT-3 inside the open recipient transaction."""

    def __init__(self, state):
        self.state = state
        self.changed = False

    def transact(self, project, recipient, reduce, *, read_only=False):
        result, changed = reduce(self.state)
        if read_only and changed:
            raise ValueError("read_only transaction cannot persist changes")
        self.changed = changed
        return result


class Staging:
    """Stage original bytes locally. The host supplies trusted publisher and dependency rights."""

    def __init__(self, path, *, authorize, clock, permits_reference=None, scope=None):
        self.store = SQLiteTransferStore(path)
        self.authorize = authorize
        self.clock = clock
        self.permits_reference = permits_reference
        self.scope = scope

    def inspect(self, envelope, expected, purpose, actor, operation):
        if self.permits_reference is not None:
            require(self.permits_reference(expected, purpose), "staging.reference",
                    "reference registered for this purpose", "ACCESS_DENIED")
        package = inspect_package(envelope.manifest, envelope.files, project_id=expected.project_id,
                                  purpose=purpose, training=True,
                                  expected_scope=self.scope,
                                  expected_manifest_sha256=expected.manifest_sha256)
        manifest = parse(envelope.manifest)
        require(self.authorize(actor, operation, expected.project_id, purpose, manifest["scope"],
                               manifest["producer"]) is True, "staging.publisher",
                "current permission for publisher and scope", "ACCESS_DENIED")
        require(package.synthetic, "staging.synthetic", "local synthetic input", "ACCESS_DENIED")
        require(package.identity == expected.identity, "staging.reference",
                "selected project, package and revision", "STALE_REVISION")
        require(package.reference == expected, "staging.reference", "pinned manifest bytes", "DIGEST_MISMATCH")
        return package

    def inspect_parent(self, envelope, pin, actor):
        limit(len(envelope.manifest), MAX_MANIFEST, "manifest")
        meta = parse(envelope.manifest)
        require(isinstance(meta, dict) and isinstance(meta.get("purpose"), str), "manifest.purpose")
        return self.inspect(envelope, pin, meta["purpose"], actor, "read")

    def stage(self, envelope: Envelope, *, expected: PackageReference, purpose: str,
              transfer_id: str, request_id: str, actor: str,
              parents: Mapping[PackageReference, Envelope] | None = None) -> dict:
        """Use the scoped CT-3 transfer ID as the retry key for the technical stage receipt."""
        require(purpose in PURPOSES, "staging.purpose", "Handover input", "PROFILE_MISMATCH")
        require(_match(request_id, ID), "staging.requestId", "identifier")
        envelope = Envelope(envelope.manifest, dict(envelope.files))
        project = expected.project_id
        recipient = "Handover"
        request = dict(action="stage", projectId=project, recipientId=recipient, slot=purpose,
                       transferId=transfer_id, reference=reference_data(expected))

        def stage_and_record(state):
            root = self.inspect(envelope, expected, purpose, actor, "publish")
            local = state.setdefault("handoverStaging", {"packets": {}, "revisions": {}, "receipts": {}})
            saved = local["receipts"].get(transfer_id)
            if saved is not None:
                require((saved["actorId"], saved["slot"], saved["reference"]) ==
                        (actor, purpose, request["reference"]), "operation.transferId",
                        "same actor, slot and original bytes", "IDEMPOTENCY_CONFLICT")
                require(local["packets"].get(expected.manifest_sha256) == envelope.pack(),
                        "staging.repository", "stored original bytes", "DIGEST_MISMATCH")
            pending = {expected: envelope}

            def lookup(pin):
                packed = local["packets"].get(pin.manifest_sha256)
                supplied = (parents or {}).get(pin)
                incoming = Envelope.unpack(packed) if packed is not None else supplied
                if packed is not None and supplied is not None:
                    require(incoming == supplied, "staging.parent",
                            "same bytes as stored parent", "DIGEST_MISMATCH")
                if incoming is None:
                    return None
                incoming = Envelope(incoming.manifest, dict(incoming.files))
                packet = self.inspect_parent(incoming, pin, actor)
                pending[pin] = incoming
                return packet

            verify_closure(root, lookup, training=True)
            for ref in pending:
                identity = "/".join((ref.package_id, ref.revision))
                old = local["revisions"].get(identity)
                require(old is None or old == ref.manifest_sha256, "staging.revision",
                        "original bytes for existing revision", "IDEMPOTENCY_CONFLICT")

            if saved is not None:
                transfer = state["transfers"].get(transfer_id)
                require(transfer is not None and transfer["slot"] == purpose
                        and transfer["reference"] == request["reference"],
                        "staging.transfer", "original prepared transfer", "STATE_CONFLICT")
                return saved, False

            transaction = BoundTransaction(state)
            result = execute(transaction, request, actor=actor,
                             authorize=lambda command, user, candidate: (
                                 command == request and user == actor and candidate == request["reference"]
                             ),
                             verify=lambda _request, _actor, candidate: candidate == request["reference"],
                             clock=self.clock)
            require(result["status"] == "staged", "operation.status", "staged transfer", "STATE_CONFLICT")

            at = self.clock()
            utc(at, "staging.receipt.recordedAt")
            receipt = dict(protocolVersion=VERSION, projectId=project, recipientId=recipient,
                           slot=purpose, transferId=transfer_id, requestId=request_id,
                           reference=request["reference"], status="staged", actorId=actor, recordedAt=at)
            for ref, packet in pending.items():
                local["packets"].setdefault(ref.manifest_sha256, packet.pack())
                local["revisions"]["/".join((ref.package_id, ref.revision))] = ref.manifest_sha256
            local["receipts"][transfer_id] = receipt
            return receipt, True

        return self.store.transact(project, recipient, stage_and_record)
