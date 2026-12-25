"""Focused unit tests for outbound/return exchange builders (E18, E19, E20, E21, E30)."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from handover.exchange_out import (
    E30_ACCEPTANCE_STATUSES,
    E30_DELIVERY_STATUSES,
    build_e18_return_data,
    build_e19_return_model,
    build_e20_handover_set,
    build_e30_status,
    record_e21_response,
)

CONTRACTS_PAYLOADS = Path(__file__).resolve().parents[3] / "Contracts" / "src" / "edwall_contracts" / "payloads-0.1.3.json"
AUDIT_SRC = Path(__file__).resolve().parents[3] / "Audit" / "src"


def _sample_e20(**overrides):
    kwargs = {
        "release_id": "rel-001",
        "release_revision": "r1",
        "baseline_id": "base-001",
        "baseline_revision": "b1",
        "recipient_id": "recipient-ops",
        "scope": {"discipline": "HVAC", "zone": "A"},
        "items": [{"id": "obj-1"}],
        "files": [{"path": "docs/passport.pdf", "sha256": "a" * 64}],
        "exceptions": [],
        "unresolved_required": [],
    }
    kwargs.update(overrides)
    return build_e20_handover_set(**kwargs)


class ExchangeOutTests(unittest.TestCase):
    def test_e20_blocks_unresolved_without_documented_exception(self):
        with self.assertRaisesRegex(ValueError, "MANDATORY_ITEMS_UNRESOLVED"):
            _sample_e20(unresolved_required=["doc-1"])

        with self.assertRaisesRegex(ValueError, "MANDATORY_ITEMS_UNRESOLVED"):
            _sample_e20(
                unresolved_required=["doc-1"],
                exceptions=[{"itemId": "doc-1", "reason": "   "}],
            )

        with self.assertRaisesRegex(ValueError, "MANDATORY_ITEMS_UNRESOLVED"):
            _sample_e20(
                unresolved_required=["doc-1"],
                exceptions=[{"itemId": "other-doc", "reason": "approved waiver"}],
            )

    def test_e20_allows_documented_exception_and_computes_canonical_sha256(self):
        result = _sample_e20(
            unresolved_required=["doc-1"],
            exceptions=[{"itemId": "doc-1", "reason": "deferred to commissioning"}],
        )
        self.assertEqual(result["purpose"], "E20")
        body = {k: v for k, v in result.items() if k != "packageSha256"}
        expected = sha256(
            json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        self.assertEqual(result["packageSha256"], expected)

        reordered = build_e20_handover_set(
            release_id="rel-001",
            release_revision="r1",
            baseline_id="base-001",
            baseline_revision="b1",
            recipient_id="recipient-ops",
            scope={"zone": "A", "discipline": "HVAC"},
            items=[{"id": "obj-1"}],
            files=[{"sha256": "a" * 64, "path": "docs/passport.pdf"}],
            exceptions=[{"reason": "deferred to commissioning", "itemId": "doc-1"}],
            unresolved_required=[{"id": "doc-1"}],
        )
        self.assertEqual(reordered["packageSha256"], result["packageSha256"])

    def test_e21_verifies_hash_validates_outcome_and_does_not_mutate_e20(self):
        e20 = _sample_e20()
        snapshot = deepcopy(e20)

        with self.assertRaisesRegex(ValueError, "PACKAGE_SHA256_MISMATCH"):
            record_e21_response(
                handover_set=e20,
                actor_id="reviewer-1",
                outcome="accepted",
                package_sha256="b" * 64,
                recorded_at="2026-12-25T10:00:00Z",
            )

        with self.assertRaises(ValueError):
            record_e21_response(
                handover_set=e20,
                actor_id="reviewer-1",
                outcome="delivered",
                package_sha256=e20["packageSha256"],
                recorded_at="2026-12-25T10:00:00Z",
            )

        for outcome in ("accepted", "accepted_with_comments", "rejected", "receipt_only"):
            resp = record_e21_response(
                handover_set=e20,
                actor_id="reviewer-1",
                outcome=outcome,
                package_sha256=e20["packageSha256"],
                notes=("checked",),
                recorded_at="2026-12-25T10:00:00Z",
            )
            self.assertEqual(resp["purpose"], "E21")
            self.assertEqual(resp["subjectId"], e20["releaseId"])
            self.assertEqual(resp["outcome"], outcome)
            self.assertEqual(resp["packageSha256"], e20["packageSha256"])
            self.assertEqual(resp["notes"], ["checked"])
            self.assertEqual(e20, snapshot)

    def test_e18_matches_contracts_and_audit_return_intake(self):
        attr = build_e18_return_data(
            release_id="rel-001",
            release_revision="r1",
            baseline_id="base-001",
            baseline_revision="b1",
            subject={"kind": "attribute", "objectId": "obj-1", "propertyId": "fireRating"},
            reason="missing value",
            responsible_id="supplier-1",
            due_at="2027-01-15T00:00:00Z",
            status="open",
            evidence=["report-1.json"],
        )
        rel = build_e18_return_data(
            release_id="rel-001",
            release_revision="r1",
            baseline_id="base-001",
            baseline_revision="b1",
            subject={
                "kind": "relation",
                "objectId": "obj-1",
                "relationId": "feeds",
                "targetId": "obj-2",
            },
            reason="wrong target",
            responsible_id="supplier-1",
            due_at="2027-01-15T00:00:00Z",
            status="reopened",
            evidence=["diff-2.json"],
        )
        contracts = json.loads(CONTRACTS_PAYLOADS.read_text(encoding="utf-8"))["types"]
        self.assertEqual(set(attr), set(contracts["return-data"]["required"]))
        self.assertEqual(set(rel), set(contracts["return-data"]["required"]))

        if str(AUDIT_SRC) not in sys.path:
            sys.path.insert(0, str(AUDIT_SRC))
        from tectum.audit.return_intake import validate_return_data_payload

        validate_return_data_payload(attr)
        validate_return_data_payload(rel)

        with self.assertRaises(ValueError):
            build_e18_return_data(
                release_id="rel-001",
                release_revision="r1",
                baseline_id="base-001",
                baseline_revision="b1",
                subject={"kind": "element", "objectId": "obj-1"},
                reason="bad subject",
                responsible_id="supplier-1",
                due_at="2027-01-15T00:00:00Z",
                status="open",
                evidence=["e1"],
            )
        with self.assertRaises(ValueError):
            build_e18_return_data(
                release_id="rel-001",
                release_revision="r1",
                baseline_id="base-001",
                baseline_revision="b1",
                subject={"kind": "attribute", "objectId": "obj-1", "propertyId": "p1"},
                reason="empty evidence",
                responsible_id="supplier-1",
                due_at="2027-01-15T00:00:00Z",
                status="open",
                evidence=[],
            )

    def test_e19_matches_contracts_return_model(self):
        payload = build_e19_return_model(
            release_id="rel-001",
            release_revision="r1",
            baseline_id="base-001",
            baseline_revision="b1",
            snapshot_id="snap-1",
            model_revision="mrev-1",
            element_id="elem-42",
            saved_view_id="view-7",
            requirement="req-geometry",
            reason="clearance clash",
            responsible_id="bim-coord",
            due_at="2027-01-20T00:00:00Z",
            status="open",
            evidence=["clash-7.png"],
        )
        contracts = json.loads(CONTRACTS_PAYLOADS.read_text(encoding="utf-8"))["types"]
        self.assertEqual(set(payload), set(contracts["return-model"]["required"]))

    def test_e30_status_keeps_delivery_distinct_from_acceptance(self):
        self.assertFalse(E30_DELIVERY_STATUSES & E30_ACCEPTANCE_STATUSES)
        contracts = json.loads(CONTRACTS_PAYLOADS.read_text(encoding="utf-8"))["types"]
        required = set(contracts["receipt"]["required"])

        for status in ("prepared", "dispatched", "received", "verified", "applied", "accepted", "rejected"):
            rec = build_e30_status(
                transfer_id="tr-1",
                request_id="req-1",
                recipient_id="recipient-ops",
                status=status,
                source_sha256="c" * 64,
                release_id="rel-001",
                baseline_id="base-001",
                recorded_at="2026-12-25T12:00:00Z",
            )
            self.assertEqual(rec["purpose"], "E30")
            self.assertTrue(required.issubset(rec))
            self.assertEqual(rec["status"], status)

        with self.assertRaises(ValueError):
            build_e30_status(
                transfer_id="tr-1",
                request_id="req-1",
                recipient_id="recipient-ops",
                status="receipt_only",
                source_sha256="c" * 64,
                release_id="rel-001",
                baseline_id="base-001",
                recorded_at="2026-12-25T12:00:00Z",
            )


if __name__ == "__main__":
    unittest.main()
