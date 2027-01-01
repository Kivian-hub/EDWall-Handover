"""One confirmed position, bound to the original Audit, 3D and Standard envelopes."""
import json
import math

from .addressed import digest, document
from .bound_audit import _packets, _timestamp, receive_audit
from .intake import exact_text, require
from .intake_preview import passport_preview


def receive_position(*, audit, model, evidence, snapshot, model_pins, placement, confirmers):
    """All pins, allowed actors and the IFC placement come from the receiver's approved local selection."""
    packets = {**audit["envelopes"], "E17": model}
    pins = audit["pins"]
    require(all(k in pins for k in ("E04", "E10", "E11", "E16", "E17")), "MISSING_PARENT", "E17")
    require(digest(evidence) == model_pins.get("evidence") and digest(snapshot) == model_pins.get("snapshot"),
            "DIGEST_MISMATCH", "E17")
    preview = receive_audit(**audit)
    _packets(packets, pins, audit["scope"], model=True)
    require(document(model.manifest, "E17").get("inputs") == [pins["E04"], pins["E16"]],
            "INPUT_MISMATCH", "E17")
    details = document(evidence, "model-evidence")
    binding, position = audit["binding"], audit["position"]
    remote = details.get("binding")
    require(isinstance(remote, dict) and exact_text(remote.get("localProjectId"))
            and remote == {**binding, "localProjectId": remote["localProjectId"]}, "INPUT_MISMATCH", "3D")
    approval = details.get("confirmation")
    require(isinstance(approval, dict) and approval.get("status") == "confirmed"
            and exact_text(approval.get("actor")) and approval["actor"] in confirmers
            and exact_text(approval.get("reason")), "NOT_APPROVED", "E17")
    _timestamp(approval.get("at"))
    revision = pins["E17"]["revision"]
    expected = dict(schema="edwall.3d.model-evidence/1", purpose="E17", recipient="Handover",
                    projectCode=binding["projectCode"], reference=pins["E17"], e04=pins["E04"],
                    e16=pins["E16"], e10=pins["E10"], objectId=position["objectId"],
                    objectRevision=position["revision"], tag=position["tag"], classId=position["classId"],
                    code=position["code"], GlobalId=position["globalId"], modelRevision=revision,
                    snapshotSha256=digest(snapshot), ifcSha256=binding["ifcSha256"], installationStatus="match")
    require(all(details.get(k) == v for k, v in expected.items()), "POSITION_MISMATCH", "E17")
    view = document(snapshot, "snapshot")
    require(isinstance(view.get("position"), list) and len(view["position"]) == 3
            and all(type(x) in (int, float) and math.isfinite(x) for x in view["position"])
            and view == dict(projectCode=binding["projectCode"], modelRevision=revision,
                             sourceSha256=binding["ifcSha256"], elementId=position["globalId"],
                             tag=position["tag"], **placement), "POSITION_MISMATCH", "snapshot")
    payload = document(model.files["data/payload.json"], "E17")
    require(payload == dict(snapshot=dict(modelRevision=revision, snapshotSha256=digest(snapshot), elementCount=1),
                            modelRevision=revision, objects=[dict(objectId=position["objectId"],
                            elementId=position["globalId"], status="confirmed", actorId=approval["actor"],
                            reason=approval["reason"])], checks=[]), "INPUT_MISMATCH", "snapshot")
    review = json.loads(preview["payload"])
    audit_origin = document(audit["raw_evidence"], "audit")["binding"]["localProjectId"]
    origin = dict(binding=binding, auditProjectId=audit_origin, modelProjectId=remote["localProjectId"],
                  references=pins, snapshot=view, snapshotSha256=digest(snapshot), confirmation=approval,
                  modelEvidenceSha256=digest(evidence))
    return passport_preview(binding, position, review["values"], audit_hash=review["audit"],
                            history=review["history"], evidence_hash=review["evidence"],
                            model_hash=pins["E17"]["manifestSha256"], installation=details["installationStatus"],
                            origin=origin)


def selection_for(*, audit, model_pins, placement, confirmers, receipts):
    """Build the object to pin in a local review. Only local policy can approve the resulting digest."""
    return dict(binding=audit["binding"], pins=audit["pins"], model=model_pins,
                evidence=audit["evidence_sha256"], scope=audit["scope"], actors=confirmers,
                position=audit["position"], placement=placement, receipts=receipts)


def reviewed_passport(catalogue, key, receipts, *, at, audit, model, evidence, snapshot, model_pins,
                      placement, confirmers):
    """Render the exact staged selection. Receipts alone cannot authorize a passport."""
    selection = selection_for(audit=audit, model_pins=model_pins, placement=placement,
                              confirmers=confirmers, receipts=receipts)
    catalogue.reviewed(key, selection)
    require(set(receipts) == {"E04", "E16", "E17"} and at.utcoffset() is not None,
            "INCOMPLETE_SET", "receipts")
    packets = {**audit["envelopes"], "E17": model}
    for flow, receipt in receipts.items():
        require(flow in packets and isinstance(receipt, dict)
                and receipt.get("reference") == audit["pins"][flow] and receipt.get("slot") == flow
                and receipt.get("status") == "staged" and receipt.get("recipientId") == "Handover"
                and receipt.get("projectId") == audit["binding"]["e04"]["projectId"]
                and exact_text(receipt.get("actorId")) and exact_text(receipt.get("transferId")),
                "INPUT_MISMATCH", flow)
        created = _timestamp(document(packets[flow].manifest, flow).get("createdAt"))
        require(created <= _timestamp(receipt.get("recordedAt")) <= at, "INVALID_TIME", flow)
    preview = receive_position(audit=audit, model=model, evidence=evidence, snapshot=snapshot,
                               model_pins=model_pins, placement=placement, confirmers=confirmers)
    catalogue.reviewed(key, selection)
    return preview


