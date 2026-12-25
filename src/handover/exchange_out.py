"""Outbound handover and return exchange payload builders (E18, E19, E20, E21, E30).

Pure, local-only builders producing Contracts- and Audit-compatible payloads without
mutating caller inputs or collapsing delivery status into business acceptance.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from hashlib import sha256
import json
from typing import Any

E21_OUTCOMES = frozenset({"accepted", "accepted_with_comments", "rejected", "receipt_only"})
RETURN_STATUSES = frozenset({"open", "reopened", "resolved", "withdrawn"})
E30_DELIVERY_STATUSES = frozenset({"prepared", "dispatched", "received", "verified", "applied"})
E30_ACCEPTANCE_STATUSES = frozenset({"accepted", "rejected"})
E30_STATUSES = E30_DELIVERY_STATUSES | E30_ACCEPTANCE_STATUSES

_HEX_CHARS = frozenset("0123456789abcdefABCDEF")
_EXCEPTION_DOC_FIELDS = ("reason", "justification", "description")
_EXCEPTION_ID_FIELDS = ("itemId", "item", "id", "subjectId", "key")


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _require_text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _require_sha256(value: Any, name: str) -> str:
    if not isinstance(value, str) or len(value) != 64 or not all(ch in _HEX_CHARS for ch in value):
        raise ValueError(f"{name} must be a 64-character hex SHA-256 digest")
    return value.lower()


def _require_str_list(values: Any, name: str, *, nonempty: bool = False) -> list[str]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Iterable):
        raise ValueError(f"{name} must be a sequence of strings")
    result = [_require_text(item, name) for item in values]
    if nonempty and not result:
        raise ValueError(f"{name} must be non-empty")
    return result


def _validate_return_subject(subject: Any) -> dict[str, str]:
    if not isinstance(subject, Mapping) or subject.get("kind") not in ("attribute", "relation"):
        raise ValueError("RETURN_SUBJECT_INVALID")
    expected = (
        {"kind", "objectId", "propertyId"}
        if subject["kind"] == "attribute"
        else {"kind", "objectId", "relationId", "targetId"}
    )
    if set(subject) != expected:
        raise ValueError("RETURN_SUBJECT_INVALID")
    return {key: _require_text(subject[key], f"subject.{key}") for key in expected}


def _copy_sequence(values: Any, name: str) -> list[Any]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Iterable):
        raise ValueError(f"{name} must be an iterable")
    return [deepcopy(item) for item in values]


def _exception_covers(exception: Any, item: Any) -> bool:
    if not isinstance(exception, Mapping):
        return False
    if not any(
        isinstance(exception.get(field), str) and exception[field].strip()
        for field in _EXCEPTION_DOC_FIELDS
    ):
        return False
    if isinstance(item, str):
        target_id = item.strip()
    elif isinstance(item, Mapping):
        raw = item.get("itemId") or item.get("id") or item.get("key")
        target_id = raw.strip() if isinstance(raw, str) else ""
    else:
        return False
    if not target_id:
        return False
    return any(exception.get(field) == target_id for field in _EXCEPTION_ID_FIELDS)


def build_e20_handover_set(
    *,
    release_id: str,
    release_revision: str,
    baseline_id: str,
    baseline_revision: str,
    recipient_id: str,
    scope: Any,
    items: Iterable[Any],
    files: Iterable[Any],
    exceptions: Iterable[Any] = (),
    unresolved_required: Iterable[Any] = (),
) -> dict[str, Any]:
    """Build a canonical E20 handover-set payload, blocking unresolved required items."""
    exceptions_list = _copy_sequence(exceptions, "exceptions")
    unresolved_list = _copy_sequence(unresolved_required, "unresolved_required")
    for missing in unresolved_list:
        if not any(_exception_covers(exc, missing) for exc in exceptions_list):
            raise ValueError("MANDATORY_ITEMS_UNRESOLVED")

    body: dict[str, Any] = {
        "purpose": "E20",
        "releaseId": _require_text(release_id, "release_id"),
        "releaseRevision": _require_text(release_revision, "release_revision"),
        "baselineId": _require_text(baseline_id, "baseline_id"),
        "baselineRevision": _require_text(baseline_revision, "baseline_revision"),
        "recipientId": _require_text(recipient_id, "recipient_id"),
        "scope": deepcopy(scope),
        "items": _copy_sequence(items, "items"),
        "files": _copy_sequence(files, "files"),
        "exceptions": exceptions_list,
    }
    body["packageSha256"] = sha256(_canonical_json(body).encode("utf-8")).hexdigest()
    return body


def record_e21_response(
    *,
    handover_set: Mapping[str, Any],
    actor_id: str,
    outcome: str,
    package_sha256: str,
    notes: Iterable[str] = (),
    recorded_at: str,
) -> dict[str, Any]:
    """Record a separate E21 response bound to the exact E20 packageSha256."""
    if not isinstance(handover_set, Mapping):
        raise ValueError("handover_set must be a mapping")
    expected_sha = _require_sha256(handover_set.get("packageSha256"), "handover_set.packageSha256")
    provided_sha = _require_sha256(package_sha256, "package_sha256")
    if provided_sha != expected_sha:
        raise ValueError("PACKAGE_SHA256_MISMATCH")
    if outcome not in E21_OUTCOMES:
        raise ValueError(f"Invalid E21 outcome: {outcome}")

    return {
        "purpose": "E21",
        "subjectId": _require_text(handover_set.get("releaseId"), "handover_set.releaseId"),
        "actorId": _require_text(actor_id, "actor_id"),
        "outcome": outcome,
        "packageSha256": provided_sha,
        "notes": _require_str_list(notes, "notes", nonempty=False),
        "recordedAt": _require_text(recorded_at, "recorded_at"),
    }


def build_e18_return_data(
    *,
    release_id: str,
    release_revision: str,
    baseline_id: str,
    baseline_revision: str,
    subject: Mapping[str, Any],
    reason: str,
    responsible_id: str,
    due_at: str,
    status: str,
    evidence: Iterable[str],
) -> dict[str, Any]:
    """Build an E18 return-data payload matching Contracts and Audit return_intake keys."""
    if status not in RETURN_STATUSES:
        raise ValueError(f"Invalid return status: {status}")
    return {
        "releaseId": _require_text(release_id, "release_id"),
        "releaseRevision": _require_text(release_revision, "release_revision"),
        "baselineId": _require_text(baseline_id, "baseline_id"),
        "baselineRevision": _require_text(baseline_revision, "baseline_revision"),
        "subject": _validate_return_subject(subject),
        "reason": _require_text(reason, "reason"),
        "responsibleId": _require_text(responsible_id, "responsible_id"),
        "dueAt": _require_text(due_at, "due_at"),
        "status": status,
        "evidence": _require_str_list(evidence, "evidence", nonempty=True),
    }


def build_e19_return_model(
    *,
    release_id: str,
    release_revision: str,
    baseline_id: str,
    baseline_revision: str,
    snapshot_id: str,
    model_revision: str,
    element_id: str,
    saved_view_id: str,
    requirement: str,
    reason: str,
    responsible_id: str,
    due_at: str,
    status: str,
    evidence: Iterable[str],
) -> dict[str, Any]:
    """Build an E19 return-model payload matching Contracts required fields."""
    if status not in RETURN_STATUSES:
        raise ValueError(f"Invalid return status: {status}")
    return {
        "releaseId": _require_text(release_id, "release_id"),
        "releaseRevision": _require_text(release_revision, "release_revision"),
        "baselineId": _require_text(baseline_id, "baseline_id"),
        "baselineRevision": _require_text(baseline_revision, "baseline_revision"),
        "snapshotId": _require_text(snapshot_id, "snapshot_id"),
        "modelRevision": _require_text(model_revision, "model_revision"),
        "elementId": _require_text(element_id, "element_id"),
        "savedViewId": _require_text(saved_view_id, "saved_view_id"),
        "requirement": _require_text(requirement, "requirement"),
        "reason": _require_text(reason, "reason"),
        "responsibleId": _require_text(responsible_id, "responsible_id"),
        "dueAt": _require_text(due_at, "due_at"),
        "status": status,
        "evidence": _require_str_list(evidence, "evidence", nonempty=True),
    }


def build_e30_status(
    *,
    transfer_id: str,
    request_id: str,
    recipient_id: str,
    status: str,
    source_sha256: str,
    release_id: str,
    baseline_id: str,
    recorded_at: str,
) -> dict[str, Any]:
    """Build an E30 receipt/status record keeping delivery separate from acceptance."""
    if status not in E30_STATUSES:
        raise ValueError(f"Invalid E30 status: {status}")
    return {
        "purpose": "E30",
        "transferId": _require_text(transfer_id, "transfer_id"),
        "requestId": _require_text(request_id, "request_id"),
        "recipientId": _require_text(recipient_id, "recipient_id"),
        "status": status,
        "sourceSha256": _require_sha256(source_sha256, "source_sha256"),
        "releaseId": _require_text(release_id, "release_id"),
        "baselineId": _require_text(baseline_id, "baseline_id"),
        "recordedAt": _require_text(recorded_at, "recorded_at"),
    }


__all__ = [
    "E21_OUTCOMES",
    "E30_ACCEPTANCE_STATUSES",
    "E30_DELIVERY_STATUSES",
    "E30_STATUSES",
    "RETURN_STATUSES",
    "build_e18_return_data",
    "build_e19_return_model",
    "build_e20_handover_set",
    "build_e30_status",
    "record_e21_response",
]
