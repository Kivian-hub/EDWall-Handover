"""Server display controls must survive navigation without changing business fields."""
import base64
import hashlib
import json
from html.parser import HTMLParser

import pytest
from secrets import token_urlsafe

from handover.auth import AuthStore
from handover.ui_theme import display_query
from test_ew08_security import _request, _serve


class _ThemePage(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.nav_labels = []
        self.scripts = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "nav":
            self.nav_labels.append(dict(attrs).get("aria-label"))
        if tag == "script":
            self.scripts.append("")

    def handle_data(self, data):
        if self.lasttag == "script" and self.scripts:
            self.scripts[-1] += data


def test_redirect_uses_only_display_choices():
    assert display_query({}) == "?lang=en"
    assert display_query({"QUERY_STRING": "lang=ru&theme=light&ui=atlas&next=ignore"}) == (
        "?lang=ru&theme=light&ui=atlas")
    assert display_query({"QUERY_STRING": "lang=ignored&theme=auto&ui=ignored"}) == "?lang=en&theme=auto"


@pytest.mark.parametrize("ui", ("atlas", "eims", "studio"))
def test_server_display_redirects_csp_and_accessible_names(tmp_path, ui):
    db = tmp_path / "auth.sqlite"
    password = token_urlsafe(24)
    AuthStore(db).add_user("reviewer", password, role="reviewer")
    prefs = f"?lang=ru&theme=light&ui={ui}"
    with _serve(tmp_path, auth_db=db) as (port, info):
        origin = {"Origin": info["origin"]}
        status, _, headers = _request(port, "POST", "/login" + prefs, headers=origin,
                                      form={"username": "reviewer", "password": password})
        assert status == 303 and headers["location"] == "/collab" + prefs
        auth = {"Cookie": headers["set-cookie"].split(";", 1)[0]}
        status, html, _ = _request(port, "GET", "/collab" + prefs, headers=auth)
        assert status == 200 and 'type="hidden" name="ui"' in html
        status, html, headers = _request(port, "GET", info["form"] + prefs, headers=auth)
        assert status == 200
        page = _ThemePage(html)
        assert "Тема" in page.nav_labels
        assert len(page.scripts) == 1
        digest = base64.b64encode(hashlib.sha256(page.scripts[0].encode()).digest()).decode()
        assert "script-src 'sha256-" + digest + "'" in headers["content-security-policy"]
        status, _, headers = _request(port, "POST", "/logout" + prefs, headers={**origin, **auth})
        assert status == 303 and headers["location"] == "/login" + prefs


def test_workspace_denial_keeps_api_status_and_browser_reentry_separate(tmp_path):
    db = tmp_path / "access.sqlite"
    auth = AuthStore(db)
    password = token_urlsafe(24)
    auth.add_user("reader", password, role="reader")
    auth.add_user("reviewer", password, role="reviewer")
    with _serve(tmp_path, auth_db=db) as (port, info):
        def sign_in(user, secret=password):
            return _request(port, "POST", "/login?lang=ru", headers={"Origin": info["origin"]},
                            form={"username": user, "password": secret})

        def denied(auth_headers, status_code, key):
            for accept in ("application/json", "*/*", "application/json,text/html", "text/html;q=0"):
                status, raw, headers = _request(port, "GET", "/collab", headers={**auth_headers, "Accept":accept})
                assert status == status_code and json.loads(raw) == {"error":key}
                assert headers["content-type"].startswith("application/json")
            for language in ("ru", "en"):
                url = "/collab?lang=" + language + "&theme=auto&q=private-input"
                status, raw, headers = _request(port, "GET", url,
                                                headers={**auth_headers, "Accept":"text/html,application/xhtml+xml"})
                assert status == status_code and headers["content-type"].startswith("text/html")
                assert headers["cache-control"] == "no-store" and "content-security-policy" in headers
                assert 'lang="' + language + '"' in raw and 'data-theme="auto"' in raw
                assert 'role="alert"' in raw and '<form method="post" action="/login?' in raw
                assert key not in raw and "private-input" not in raw

        denied({}, 401, "authentication-required")
        status, raw, _ = sign_in("reader", "incorrect-value")
        assert status == 401 and "Неверное имя" in raw and "incorrect-value" not in raw
        status, _, headers = sign_in("reader")
        assert status == 303
        cookie = {"Cookie": headers["set-cookie"].split(";", 1)[0]}
        assert _request(port, "GET", "/collab", headers=cookie)[0] == 200
        auth.revoke_capability("reader", "read")
        denied(cookie, 403, "forbidden")
        status, _, headers = sign_in("reviewer")
        assert status == 303
        reviewer = {"Cookie": headers["set-cookie"].split(";", 1)[0]}
        assert _request(port, "GET", "/collab", headers=reviewer)[0] == 200
        denied(cookie, 403, "forbidden")


def test_workspace_without_sign_in_never_offers_an_inactive_form(tmp_path):
    with _serve(tmp_path, principal="anonymous") as (port, _):
        status, raw, headers = _request(port, "GET", "/collab?lang=ru", headers={"Accept":"text/html"})
        assert status == 401 and headers["content-type"].startswith("text/plain")
        assert "координатора" in raw and "<form" not in raw
