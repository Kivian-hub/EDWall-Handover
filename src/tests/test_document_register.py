"""Read and write real project-scoped document links through the local server."""
from hashlib import sha256
import json

from test_ew08_security import _request, _serve


PATH = "/collab/documents/state"


def checksum(value):
    return sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def payload(current, *events, project=None):
    prior = current["registry"]
    registry = {**prior, "project": project or prior["project"], "events": [*prior["events"], *events]}
    return {"base": current["sha256"], "registry": registry, "sha256": checksum(registry)}


def link(identity="first", tag="M-007"):
    return dict(id=identity, parent="", module="Audit", tag=tag, document="Насос.pdf", page=4, fragment="Схема",
                locator="Sheet 2", revision="02", sha256="0"*64, author="", note="", at="",
                origin="mention", action="found")


def test_project_register_keeps_exact_tag_history_and_checks_authority(tmp_path):
    with _serve(tmp_path) as (port, info):
        headers = {"Origin": info["origin"]}

        def submit(data):
            return _request(port, "POST", PATH, data, headers=headers)

        for lang, title in [("ru", "Связи с документами"), ("en", "Document links")]:
            status, html, meta = _request(port, "GET", "/collab/documents?lang=" + lang)
            assert status == 200 and title in html
            assert "script-src 'sha256-" in meta["content-security-policy"]
        empty = json.loads(_request(port, "GET", PATH)[1])["documentLinks"]
        assert empty["registry"]["events"] == []
        first = link()
        source = payload(empty, first)
        assert submit(payload(empty, dict(first, module="3D")))[0] == 400
        assert _request(port, "POST", PATH, source)[0] == 403
        assert submit(payload(empty, first, project="different"))[0] == 400
        assert submit(payload(empty, first, link(tag="m-007", identity="another")))[0] == 400
        assert submit({**source, "sha256": "d"*64})[0] == 400
        assert submit(payload(empty, first, first))[0] == 400
        status, data, _ = submit(source)
        assert status == 200
        linked = json.loads(data)["documentLinks"]
        assert linked["sha256"] == source["sha256"]
        assert submit(source)[0] == 200
        assert submit(payload(empty, link("stale")))[0] == 409
        assert submit({**payload(empty), "base": linked["sha256"]})[0] == 400
        decision = dict(first, module="Audit", id="approval", parent="first", action="confirm",
                        author="Иван", at="2026-12-29T10:00:00.001Z", note="Проверено")
        for attempt in [dict(decision, page=2), dict(decision, parent="wrong"), dict(decision, author="")]:
            assert submit(payload(linked, attempt))[0] == 400
        final = payload(linked, decision, link("second", tag="L-014"))
        assert submit(final)[0] == 200
    with _serve(tmp_path, principal="reader") as (port, info):
        result = json.loads(_request(port, "GET", PATH)[1])
        assert not result["writable"]
        assert result["documentLinks"]["registry"] == final["registry"]
        assert _request(port, "POST", PATH, final, headers={"Origin": info["origin"]})[0] == 403
    with _serve(tmp_path, principal="anonymous") as (port, _):
        assert _request(port, "GET", PATH)[0] == 401


def test_portable_document_register():
    from pathlib import Path
    import shutil
    import subprocess

    import pytest
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for the Portable exchange test")
    subprocess.run([node, str(Path(__file__).with_name("portable_register.cjs"))], check=True, timeout=30)
