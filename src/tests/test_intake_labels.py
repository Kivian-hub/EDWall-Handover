from types import SimpleNamespace

import pytest

from handover.delivery_set import Intake, PROFILES, file_label


@pytest.mark.parametrize("profile", PROFILES)
def test_intake_labels_keep_the_wire_names_private(profile):
    pages = []
    intake = SimpleNamespace(server=SimpleNamespace(profile=profile, project="NPS",
                                                    expected="b" * 64), page=pages.append)
    Intake.form(intake)
    html, = pages
    role, _, fields = PROFILES[profile]
    assert "Contracts ZIP" not in html
    assert f" · {role} · " not in html and f" · {profile}<" not in html
    for name, label in fields.items():
        assert f'name="{name}"' in html and file_label(label) in html
        assert any("А" <= ch <= "я" for ch in label)
    receipt = Intake.receipt_rows(profile, dict.fromkeys(fields, "a" * 64))
    assert receipt.count("a" * 64) == len(fields)
    assert all(file_label(label) in receipt for label in fields.values())
    assert all(f"<p>{name} · " not in receipt for name in fields)


def test_role_is_escaped_in_assignment_page():
    from handover.intake_http import page
    raw, = page(lambda *_: None, {}, 'Review "A" & B')
    assert b'data-role="Review &quot;A&quot; &amp; B"' in raw

@pytest.mark.parametrize("cases", (False, True))
def test_incoming_delivery_names_show_actor_without_internal_roles(cases):
    from handover.audit_receipt import ReceiptWindow
    pages = []
    ReceiptWindow.form(SimpleNamespace(server=SimpleNamespace(cases=cases), page=pages.append))
    html, = pages
    assert not any(term in html for term in ("R13", "R15", "Contracts"))
    assert ("Asset owner" if cases else "Handover coordinator") in html
    assert ("Комплект закупок" if cases else "Выгрузка Audit") in html


def test_enrolment_manifest_pattern_accepts_an_entire_sha256():
    import re
    from handover.enrol import Operator
    pages = []
    request = SimpleNamespace(server=SimpleNamespace(incoming=True, roles=["R05", "R13"]),
                              valid=lambda: True, page=pages.append)
    Operator.do_GET(request)
    html, = pages
    pattern = re.search('pattern="([^"]+)"', html).group(1)
    assert re.fullmatch(pattern, "2d"*32)
    assert not re.fullmatch(pattern, "264")
    assert "R05" not in html and "R13" not in html
