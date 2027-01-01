"""Smoke tests for Handover Stage 2-3 security headers, UI parity, and validation."""
from datetime import datetime
from io import BytesIO
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from handover.build_prototype import demo_snapshots, render_prototype
from handover.collaboration import CollabApplication, CollabWorkspace
from handover.decision_entry import DecisionEntry
from handover.decision_server import DecisionServer
from handover.decision_store import DecisionStore
from handover.server_local import PERMISSIONS, _LOGIN_CSP, _login_html, build_case

ROOT = Path(__file__).resolve().parents[2]
AT = datetime.fromisoformat("2026-12-24T11:59:59+00:00")


def _call_with_headers(app, path, query="", user="reviewer"):
    env = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "REMOTE_USER": user,
        "CONTENT_LENGTH": "0",
        "wsgi.input": BytesIO(b""),
    }
    captured = {}

    def start_response(status, headers):
        captured["status"] = int(status.split()[0])
        captured["headers"] = {k.lower(): v for k, v in headers}

    body = b"".join(app(env, start_response)).decode("utf-8")
    return captured["status"], captured["headers"], body


def test_login_html_has_csp_skip_link_header_and_light_default():
    assert "frame-ancestors 'none'" in _LOGIN_CSP
    assert "form-action 'self'" in _LOGIN_CSP
    html = _login_html()
    assert 'data-theme="light"' in html
    assert 'class="skip-link"' in html
    assert "<header>" in html and "</header>" in html
    assert "box-sizing:border-box" in html
    assert "@media print" in html
    assert "prefers-reduced-motion" in html


def test_collaboration_counts_filtered_decisions_and_attachments(tmp_path):
    case = build_case(demo_snapshots()[1])
    server = DecisionServer(DecisionStore(tmp_path / "decisions.sqlite"), case, PERMISSIONS, lambda: AT)
    workspace = CollabWorkspace(tmp_path / "collab.sqlite")
    collab = CollabApplication(server, workspace, lambda: AT)
    assert server.submit("reviewer", "Review-001", "conditional", lambda status, data: status) == 201
    for name in ("Pump-01.txt", "Pump-02.txt"):
        workspace.add_attachment("Review-001", name, "Notes", "reviewer", AT)

    for lang, links, attachments, matches in (
        ("en", "Decision links", "Attachments", "Matches"),
        ("ru", "Ссылки на решения", "Вложения", "Совпадения"),
    ):
        for query, decisions, files in (("Review", 1, 2), ("Pump-01", 0, 1), ("missing", 0, 0)):
            status, _, html = _call_with_headers(collab, "/collab", f"lang={lang}&q={query}")
            assert status == 200
            assert f"<h2>{links} · {matches} · {decisions}</h2>" in html
            assert f"<h2>{attachments} · {matches} · {files}</h2>" in html
            assert html.count('href="/collab/attachments/') == files


def test_collab_and_entry_security_headers_and_structure(tmp_path):
    snapshot = demo_snapshots()[1]
    case = build_case(snapshot)
    store = DecisionStore(tmp_path / "decisions.sqlite")
    server = DecisionServer(store, case, PERMISSIONS, lambda: AT)
    collab = CollabApplication(server, CollabWorkspace(tmp_path / "collab.sqlite"), lambda: AT)
    entry = DecisionEntry(server, origin="http://127.0.0.1:1")

    for app, path in ((collab, "/collab"), (entry, entry.path)):
        status, headers, html = _call_with_headers(app, path)
        assert status == 200
        csp = headers.get("content-security-policy", "")
        assert "frame-ancestors 'none'" in csp
        assert "form-action 'self'" in csp
        assert 'data-theme="light"' in html
        assert "<body>" in html and 'class="skip-link"' in html
        assert "<header>" in html and "@media print" in html
        assert "prefers-reduced-motion" in html
        assert "<p></p>" not in html

    # Empty lists should render explicit empty-state messages instead of bare <ul></ul>
    _, _, collab_html = _call_with_headers(collab, "/collab")
    assert "<ul></ul>" not in collab_html
    assert "No matching decisions." in collab_html
    assert "No matching attachments." in collab_html
    assert "No recent jobs." in collab_html


def test_portable_prototype_ui_and_a11y_fixes():
    html = render_prototype(demo_snapshots())
    assert 'data-theme="light"' in html
    assert 'value="auto"' in html
    assert 'id="import-trigger"' in html
    assert 'class="io-bar"' in html
    assert 'aria-pressed": active ? "true" : "false"' in html
    assert ".io-bar, .readiness" in html
    assert "--paper: white; --surface: white;" in html
    assert 'id="interface"' not in html and 'value="eims"' not in html
    assert 'resolveTheme(byId("theme").value)' in html and 'edwall.studio.density.v1' in html
    assert 'data-aria-label="navAriaLabel"' in html


def test_banner_svgs_parse_as_strict_xml():
    for name in ("banner-light.svg", "banner-dark.svg"):
        path = ROOT / "docs" / "images" / name
        root = ET.fromstring(path.read_text(encoding="utf-8"))
        assert root.tag.endswith("svg")
        text = path.read_text(encoding="utf-8")
        assert "E28–E30" not in text
        assert "CUSTOMER HANDOVER" in text
        assert all(code not in text for code in ("E04", "E16", "E21", "E30"))


def test_server_delivery_source_security_headers_and_error_map():
    source = (ROOT / "src" / "handover" / "server_delivery.py").read_text(encoding="utf-8")
    from handover.ui_theme import PAGE_CSP, _PREFERENCES
    import base64
    import hashlib
    digest = base64.b64encode(hashlib.sha256(_PREFERENCES.encode()).digest()).decode()
    assert """("Content-Security-Policy", "connect-src 'self'; " + PAGE_CSP)""" in source
    assert "frame-ancestors 'none'" in PAGE_CSP
    assert PAGE_CSP.split("script-src ")[1] == "'sha256-" + digest + "'"
    assert "Referrer-Policy" in source
    assert "INVALID_FORM" in source and "DIGEST_MISMATCH" in source and "IDEMPOTENCY_CONFLICT" in source
    assert "theme_links" in source and "AUTO_DARK_CSS" in source
    assert "/logout" in source
