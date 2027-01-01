"""The downloadable local review works without access to any sibling repository."""

from hashlib import sha256
import json
import os
import subprocess
import sys
from zipfile import ZipFile

import pytest

from handover import build_server_bundle as builder


def test_public_server_uses_only_declared_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(builder, "CT3_ARCHIVE", tmp_path / "unavailable.zip")
    output = tmp_path / "server.zip"
    manifest = builder.build(output, external_contracts=True)
    copy = tmp_path / "copy.zip"
    builder.build(copy, external_contracts=True)
    assert output.read_bytes() == copy.read_bytes()
    with pytest.raises(ValueError):
        builder.build(copy, external_contracts=True, local_runtime=tmp_path / "runtime.zip")
    assert manifest["dependencies"]["bundled"] == {}
    assert manifest["dependencies"]["optionalPackages"] == []
    app = tmp_path / "app"
    with ZipFile(output) as archive:
        assert archive.testzip() is None
        assert json.loads(archive.read("MODULE.json")) == manifest
        assert set(archive.namelist()) == set(manifest["files"]) | {"MODULE.json"}
        for name, item in manifest["files"].items():
            assert name.startswith(("handover/", "examples/")) or name in {"README.md", "NOTICE", "LICENSE"}
            assert "edwall_contracts" not in name and "tectum/" not in name
            assert (app / name).resolve().is_relative_to(app)
            body = archive.read(name)
            assert item == {"bytes": len(body), "sha256": sha256(body).hexdigest()}
        archive.extractall(app)

    def run(*options):
        return subprocess.run(
            [sys.executable, "-B", "-S", "-X", "utf8", "-m", "handover.server_local", *options],
            cwd=app, env=dict(os.environ, PYTHONPATH=""), input=b"", capture_output=True, timeout=15)

    process = run("serve", "--data-dir", "review", "--principal", "reviewer", "--stop-on-eof")
    assert process.returncode == 0, process.stderr
    assert json.loads(process.stdout)["origin"].startswith("http://127.0.0.1:")
    assert (app / "review" / "decisions.sqlite").exists()
    process = run("serve", "--data-dir", "transfer", "--ct3-rehearsal", "--stop-on-eof")
    assert process.returncode == 0, process.stderr
    assert json.loads(process.stdout)["ct3Rehearsal"]
    process = run("serve", "--data-dir", "invalid", "--auth-db", "accounts.sqlite",
                  "--receive-policy", "receive.json", "--stop-on-eof")
    assert process.returncode == 2, process.stderr
    assert b"Traceback" not in process.stderr
    assert not (app / "accounts.sqlite").exists()
    assert not (app / "invalid").exists()
