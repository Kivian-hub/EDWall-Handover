"""Separate local activation for synthetic packages staged with pinned CT-3."""

from edwall_contracts.package import PackageReference, verify_closure
from edwall_contracts.transfer import execute
from tectum.contracts.validation import require

from .staging import BoundTransaction, Envelope, PURPOSES, Staging, reference_data


class Activation:
    """Use CT-3 preview, activation and resume with Handover's original staged bytes."""

    def __init__(self, path, *, authorize, clock, permits_reference=None, scope=None, inspection=None):
        self.inspection = inspection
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
            assessment = None
            if purpose in ("E16", "E17"):
                # The report cannot be downgraded to an unqualified technical receipt.
                for packet in (root, *checked.values()):
                    if packet.purpose == "E16" and "data/inspection.json" in from_store(packet.reference).files:
                        require(self.inspection is not None, "inspection.policy", "local inspection policy", "ACCESS_DENIED")
                if self.inspection is not None and action != "resume":
                    pins = self.inspection.pins
                    require(expected == pins[purpose], "inspection.candidate", "registered candidate", "STALE_REVISION")
                    envelopes = {flow: from_store(pin) for flow, pin in pins.items()}
                    packets_by_flow = {flow: lookup(pin) for flow, pin in pins.items()}
                    # Model staging depends on the agreed data. Evaluate both before
                    # data activation, then require active data before model activation.
                    slots = dict(state["slots"])
                    for flow in (("E16", "E17") if purpose == "E16" else ("E17",)):
                        slots[flow] = {"active": reference_data(pins[flow])}
                    assessment = self.inspection.assess(packets_by_flow, envelopes, actor, slots)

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
            if assessment is not None and action == "preview":
                result = {**result, "inspection": assessment}
            return result, transaction.changed

        return self.staging.store.transact(project, recipient, apply)
