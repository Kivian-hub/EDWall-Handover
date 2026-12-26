"""Separate local activation for synthetic packages staged with pinned CT-3."""

from edwall_contracts.package import PackageReference, verify_closure
from edwall_contracts.transfer import execute
from tectum.contracts.validation import require

from .staging import BoundTransaction, Envelope, PURPOSES, Staging, reference_data


class Activation:
    """Use CT-3 preview, activation and resume with Handover's original staged bytes."""

    def __init__(self, path, *, authorize, clock, permits_reference=None, scope=None):
        self.staging = Staging(path, authorize=authorize, clock=clock, permits_reference=permits_reference,
                               scope=scope)

    def preview(self, *, expected: PackageReference, purpose: str, transfer_id: str, actor: str):
        return self._operate("preview", expected, purpose, transfer_id, actor)

    def activate(self, *, expected: PackageReference, purpose: str, transfer_id: str, actor: str,
                 expected_generation: int, request_id: str, idempotency_key: str):
        return self._operate("activate", expected, purpose, transfer_id, actor,
                             expectedGeneration=expected_generation, requestId=request_id,
                             idempotencyKey=idempotency_key)

    def resume(self, *, expected: PackageReference, purpose: str, transfer_id: str, actor: str):
        return self._operate("resume", expected, purpose, transfer_id, actor)

    def _operate(self, action, expected, purpose, transfer_id, actor, **fields):
        require(purpose in PURPOSES, "activation.purpose", "Handover input", "PROFILE_MISMATCH")
        project, recipient = expected.project_id, "Handover"
        reference = reference_data(expected)
        request = dict(action=action, projectId=project, recipientId=recipient, slot=purpose,
                       transferId=transfer_id, **fields)

        def apply(state):
            local = state.get("handoverStaging", {})
            staged = local.get("receipts", {}).get(transfer_id)
            require(staged is not None, "activation.transferId", "locally staged transfer",
                    "REVISION_UNAVAILABLE")
            require(staged["slot"] == purpose and staged["reference"] == reference,
                    "activation.reference", "same staged revision and purpose", "STALE_REVISION")
            packets = local["packets"]

            def from_store(pin):
                packed = packets.get(pin.manifest_sha256)
                require(packed is not None, "activation.repository", "original staged bytes",
                        "REVISION_UNAVAILABLE")
                return Envelope.unpack(packed)

            operation = "activate" if action == "activate" else "read"
            root = self.staging.inspect(from_store(expected), expected, purpose, actor, operation)
            checked = {}

            def lookup(pin):
                if pin not in checked:
                    checked[pin] = self.staging.inspect_parent(from_store(pin), pin, actor)
                return checked[pin]

            verify_closure(root, lookup, training=True)

            def authorize(_request, user, candidate):
                if user != actor:
                    return False
                if candidate != reference:
                    pin = PackageReference(*(candidate[field] for field in (
                        "projectId", "packageId", "revision", "kind", "manifestSha256"
                    )))
                    lookup(pin)
                return True

            transaction = BoundTransaction(state)
            result = execute(transaction, request, actor=actor, authorize=authorize,
                             verify=lambda _request, _actor, candidate: candidate == reference,
                             clock=self.staging.clock)
            return result, transaction.changed

        return self.staging.store.transact(project, recipient, apply)
