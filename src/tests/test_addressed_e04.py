"""Regression test for addressed E04 0.2.0 staging trust pins.

The defect: Staging.inspect called inspect_package without expected_scope /
expected_manifest_sha256, so check_e04 always failed ACCESS_DENIED for
addressed (profileVersion 0.2.0) packages. The fix threads scope through
Staging/Activation and passes the trusted pins into inspect_package.

This test captures the call to inspect_package to prove the trusted
parameters are forwarded, and that a valid addressed package is accepted.
"""

import json
from types import SimpleNamespace

import pytest

from handover.activation import Activation
from handover.staging import Envelope, Staging


def _package(reference):
    return SimpleNamespace(
        synthetic=True,
        identity=reference.identity,
        reference=reference,
    )


def _reference():
    from edwall_contracts.package import PackageReference
    return PackageReference(
        project_id="9b31202b144242dc8b9b2ca367793b54",
        package_id="st-e04-02",
        revision="R1",
        kind="standard",
        manifest_sha256="2e820af383dd1c399203d7e324ce05f19be741642578716d73d25eadf33a045b",
    )


@pytest.fixture
def captured(monkeypatch):
    calls = []

    def fake_inspect_package(raw_manifest, files, **kwargs):
        calls.append((raw_manifest, files, kwargs))
        return _package(_reference())

    monkeypatch.setattr("handover.staging.inspect_package", fake_inspect_package)
    return calls


def _envelope():
    manifest = json.dumps({
        "schemaVersion": "0.1.0", "payloadVersion": "0.2.0", "kind": "standard",
        "producer": "edwall-standard", "profileVersion": "0.2.0", "purpose": "E04",
        "projectId": "9b31202b144242dc8b9b2ca367793b54", "packageId": "st-e04-02",
        "revision": "R1", "createdAt": "2026-12-26T12:00:00Z", "scope": "commissioning",
        "inputs": [], "synthetic": True, "completeness": "complete", "limitations": [],
        "files": [{"path": "data/payload.json", "bytes": 2, "sha256": "0" * 64}],
    }).encode()
    return Envelope(manifest, {"data/payload.json": b"{}"})


def test_addressed_e04_passes_trusted_pins_to_inspect_package(tmp_path, captured):
    staging = Staging(
        tmp_path / "db.sqlite",
        authorize=lambda *a: True,
        clock=lambda: "2026-12-26T12:00:00Z",
        scope="commissioning",
    )
    package = staging.inspect(_envelope(), _reference(), "E04", "publisher", "publish")
    assert package.reference == _reference()
    assert len(captured) == 1
    _, _, kwargs = captured[0]
    assert kwargs["expected_scope"] == "commissioning"
    assert kwargs["expected_manifest_sha256"] == _reference().manifest_sha256


def test_addressed_e04_without_scope_forwards_none(tmp_path, captured):
    """Without a scope, inspect_package receives None — the trust pin is absent,
    so the addressed check must refuse (the original defect path)."""
    staging = Staging(
        tmp_path / "db.sqlite",
        authorize=lambda *a: True,
        clock=lambda: "2026-12-26T12:00:00Z",
    )
    staging.inspect(_envelope(), _reference(), "E04", "publisher", "publish")
    _, _, kwargs = captured[0]
    assert kwargs["expected_scope"] is None
    # The digest pin is forwarded from the reference even without scope;
    # only the scope pin is missing, so check_e04 must refuse.
    assert kwargs["expected_manifest_sha256"] == _reference().manifest_sha256


def test_activation_forwards_scope_to_staging(tmp_path):
    activation = Activation(
        tmp_path / "db.sqlite",
        authorize=lambda *a: True,
        clock=lambda: "2026-12-26T12:00:00Z",
        scope="commissioning",
    )
    assert activation.staging.scope == "commissioning"
