"""Server display controls must survive navigation without changing business fields."""
import base64
import hashlib
from html.parser import HTMLParser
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


def test_server_display_redirects_csp_and_accessible_names(tmp_path):
    db = tmp_path / "auth.sqlite"
    password = token_urlsafe(24)
    AuthStore(db).add_user("reviewer", password, role="reviewer")
    prefs = "?lang=ru&theme=light&ui=eims"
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
