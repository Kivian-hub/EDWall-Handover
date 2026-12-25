"""Regression tests for handover.e04_draft."""

import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


CONTRACTS_SRC = Path(__file__).resolve().parents[3] / "Contracts" / "src"
if CONTRACTS_SRC.is_dir() and str(CONTRACTS_SRC) not in sys.path:
    sys.path.insert(0, str(CONTRACTS_SRC))

e04_draft = pytest.importorskip("handover.e04_draft")


def test_inspect_draft_e04_030_preserves_unknown_requirements(monkeypatch):
    checked = SimpleNamespace(
        synthetic=True,
        project_id="P1",
        package_id="PKG1",
        revision="R1",
        manifest_sha256="a" * 64,
    )
    native = SimpleNamespace(
        package_id="NAT1",
        publication_sha256="b" * 64,
        tables={
            "Requirements": [
                {"id": "ATTR-U", "class_id": "C1", "attribute_id": "A1", "stage_id": "S1", "state": "undetermined"},
            ],
            "ClassRules": [],
        },
    )
    monkeypatch.setattr(e04_draft, "inspect_package", lambda *a, **kw: checked)
    monkeypatch.setattr(e04_draft, "inspect_standard", lambda *a, **kw: native)

    payload = {
        "format": "csv",
        "nativeVersion": "1.0.0",
        "stageId": "S1",
        "classes": [{"classId": "C1"}],
        "documents": [{"ruleId": "DOC-U", "state": "undetermined"}],
        "relations": [],
        "geometry": [{"classId": "GEO-U", "state": "undetermined"}],
        "completeness": [],
        "projectProfile": {"id": "PROF1", "version": "0.3.0", "sha256": "c" * 64},
    }
    profile = {
        "relationRules": [
            {"id": "REL-U", "mandatory": None, "applicability": {"state": "applicable"}},
        ],
        "criteria": [
            {"category": "COMP-U", "mandatory": None},
        ],
    }
    files = {
        "data/payload.json": json.dumps(payload).encode("utf-8"),
        "data/native.zip": b"fake",
        "data/project-profile.json": json.dumps(profile).encode("utf-8"),
    }
    trust = e04_draft.DraftE04Trust(
        project_id="P1",
        scope="HO-1",
        manifest_sha256="a" * 64,
        profile_version=e04_draft.PROJECT_PROFILE_VERSION,
    )
    preview = e04_draft.inspect_draft_e04(b"{}", files, trust=trust)

    assert preview.unknown == (
        ("attributes", "ATTR-U"),
        ("documents", "DOC-U"),
        ("geometry", "GEO-U"),
        ("relations", "REL-U"),
        ("completeness", "COMP-U"),
    )
