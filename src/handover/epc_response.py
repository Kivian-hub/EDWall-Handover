"""A local E20 reference, a technical receipt, and the recipient's separate decision."""
from io import BytesIO
from zipfile import ZipFile

from .addressed import digest, document
from .epc_export import verify_copy
from .exchange_out import build_e20_handover_set, record_e21_response, build_e30_status
from .intake import require
from .scoped import fingerprint


def handover(manifest, archive_sha256):
    scope = manifest["scope"]
    return build_e20_handover_set(
        release_id="HO-" + archive_sha256[:24], release_revision=scope["edition"],
        baseline_id=scope["scopeSha256"], baseline_revision=scope["edition"],
        recipient_id=manifest["recipient"], scope={**scope, "training": True, "fullProject": False},
        items=[manifest["position"]], files=[dict(name="copy.zip", sha256=archive_sha256)])


def receipt_or_decision(user, action, data, events, at):
    record = events["issue"]["evidence"]
    release = record["E20"]
    require(user == release["recipientId"] == data["recipientId"] and
            release["packageSha256"] == data["packageSha256"] and
            record["archiveSha256"] == data["archiveSha256"], "INPUT_MISMATCH", "E20")
    if action == "receipt":
        outcome, status = "receipt_only", "received"
    else:
        technical = events["receipt"]["evidence"]["E21"]
        require(technical["actorId"] == user and technical["outcome"] == "receipt_only"
                and technical["packageSha256"] == data["packageSha256"]
                and data["outcome"] in ("accepted", "accepted_with_comments", "rejected"),
                "INVALID_TRANSITION", "E21")
        outcome = data["outcome"]
        status = "rejected" if outcome == "rejected" else "accepted"
    notes = [] if outcome in ("accepted", "receipt_only") else [data["reason"]]
    response = record_e21_response(handover_set=release, actor_id=user, outcome=outcome,
                                   package_sha256=data["packageSha256"], notes=notes, recorded_at=at)
    result = build_e30_status(transfer_id=release["releaseId"], request_id=data["requestId"],
                              recipient_id=user, status=status, source_sha256=fingerprint(response),
                              release_id=release["releaseId"], baseline_id=release["baselineId"], recorded_at=at)
    return dict(E21=response, E30=result, archiveSha256=record["archiveSha256"], technical=action == "receipt",
                businessDecision=None if action == "receipt" else outcome, training=True,
                externalTransmission=False, operationalAcceptance=False)


def compare_copies(first, previous_pin, second, current_pin, project, recipient):
    """Use only two independently pinned copies for the same position and recipient."""
    def open_copy(raw, pin):
        manifest = verify_copy(raw, pin, project, recipient)
        with ZipFile(BytesIO(raw)) as z:
            packet = document(z.read("passport.json"), "passport")
            body = packet["payload"].encode()
            require(digest(body) == packet["sha256"], "DIGEST_MISMATCH", "passport")
            fields = document(body, "values")
            return manifest, {v["slot"]: v for v in fields["values"]}

    left, a = open_copy(first, previous_pin)
    right, b = open_copy(second, current_pin)
    require(left["scope"]["objectId"] == right["scope"]["objectId"], "WRONG_TARGET", "compare")
    def differences(before, after):
        return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    return dict(project=project, recipient=recipient, previous=previous_pin, current=current_pin,
                changedFields=differences(a, b), changedMembers=differences(left["files"], right["files"]),
                changedApproval=left["acceptanceSha256"] != right["acceptanceSha256"],
                changedEdition=left["scope"]["edition"] != right["scope"]["edition"])

