"""Tests for EW-06 ATLAS gap fixes: Server theme/lang/login, Portable nav/readiness."""

from datetime import datetime
from io import BytesIO
import json
from pathlib import Path

from handover.build_prototype import demo_snapshots, render_prototype
from handover.collaboration import CollabApplication, CollabWorkspace
from handover.decision_entry import DecisionEntry
from handover.decision_server import DecisionServer
from handover.decision_store import DecisionStore
from handover.register import materialize_register
from handover.server_local import PERMISSIONS, _login_html, build_case

ROOT = Path(__file__).resolve().parents[2]
AT = datetime.fromisoformat("2026-12-24T11:59:59+00:00")


def _server(tmp_path):
    snapshot = materialize_register(*[(ROOT / "fixtures/ho-1-pre" / n).read_bytes()
                                       for n in ("e04.json", "e16.json", "e17.json")])
    case = build_case(snapshot)
    store = DecisionStore(tmp_path / "decisions.sqlite")
    server = DecisionServer(store, case, PERMISSIONS, lambda: AT)
    return server, store


def _call_html(app, path, query, user="reviewer"):
    env = {"REQUEST_METHOD": "GET", "PATH_INFO": path, "QUERY_STRING": query,
           "REMOTE_USER": user, "CONTENT_LENGTH": "0", "wsgi.input": BytesIO(b"")}
    got = {}
    def start_response(status, headers): got["status"] = int(status.split()[0])
    body = b"".join(app(env, start_response)).decode("utf-8")
    return got["status"], body


def test_server_entry_theme_explicit_and_auto_prefers(tmp_path):
    server, _ = _server(tmp_path)
    entry = DecisionEntry(server, origin="http://127.0.0.1:1")
    status, html = _call_html(entry, entry.path, "lang=ru&theme=dark")
    assert status == 200
    assert '<html lang="ru" data-theme="dark">' in html
    assert "Решения Handover" in html
    assert "theme=auto" in html and ">Светлая</a>" in html and ">Авто</a>" in html
    assert "prefers-color-scheme: dark" in html and ':root[data-theme="auto"]' in html
    status, html = _call_html(entry, entry.path, "")
    assert status == 200 and '<html lang="en" data-theme="light">' in html
    assert "EDWall · Handover" in html and "global-nav" in html
    assert "Decision form" in html and "Collaboration workspace" in html
    status, html = _call_html(entry, entry.path, "theme=auto")
    assert status == 200 and '<html lang="en" data-theme="auto">' in html
    assert "prefers-color-scheme: dark" in html


def test_server_collab_theme_and_language_links(tmp_path):
    server, _ = _server(tmp_path)
    collab = CollabApplication(server, CollabWorkspace(tmp_path / "collab.sqlite"), lambda: AT)
    status, html = _call_html(collab, "/collab", "lang=ru&theme=dark")
    assert status == 200
    assert '<html lang="ru" data-theme="dark">' in html
    assert "Совместная работа в Handover" in html
    assert '/review?lang=ru' in html
    assert "prefers-color-scheme: dark" in html and "global-nav" in html
    assert "theme=auto" in html and ">Светлая</a>" in html and ">Авто</a>" in html
    assert 'value="dark"' in html  # language+theme links carry preference
    status, html = _call_html(collab, "/collab", "lang=en")
    assert status == 200 and '<html lang="en" data-theme="light">' in html
    status, html = _call_html(collab, "/collab", "lang=en&theme=auto")
    assert status == 200 and '<html lang="en" data-theme="auto">' in html


def test_login_page_is_translated_and_theme_aware():
    html = _login_html(lang="ru", theme="dark")
    assert 'lang="ru"' in html and 'data-theme="dark"' in html
    assert "Вход в Handover" in html and "Имя пользователя" in html and "Войти" in html
    assert "prefers-color-scheme: dark" in html
    assert "/login?lang=ru" in html and "theme=auto" in html and ">Светлая</a>" in html
    html = _login_html(lang="en", theme="light")
    assert 'lang="en"' in html and 'data-theme="light"' in html and '@media screen and (prefers-color-scheme: dark)' in html
    assert "Handover sign in" in html
    html = _login_html(lang="en", theme="auto")
    assert 'lang="en"' in html and 'data-theme="auto"' in html


def test_portable_has_global_nav_and_issuance_readiness():
    html = render_prototype(demo_snapshots())
    assert 'id="global-nav"' in html and 'id="issuance-readiness"' in html
    assert "readinessMetrics" in html and "readiness-rows" in html
    assert "Готовность к выдаче" in html and "Issuance readiness" in html
    assert "navStandalone" in html and "readinessGeometry" in html
