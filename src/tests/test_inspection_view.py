"""Reader-facing summaries are separate from package diagnostics and machine fields."""
import pytest
from types import SimpleNamespace

from handover.inspection_view import render_inspection, render_refusal
from handover.ui_theme import case_label


def sample():
    asset = dict(objectId="internal-asset", site="West", position="P-101", instance="SN-19", revision="B")
    check = dict(objectId=asset["objectId"], propertyName="Pump & motor", evidence="certificate",
                 ruleId="internal-rule", outcome="passed", original="0002", value="0002", source="Vendor",
                 documentId="D-007", documentRevision="A", author="<author>", reason="Site procedure",
                 applicability="required", criticality="blocking", locator="data/source.json#/1")
    metric = dict(known_denominator=1, numerator=1, missing=[], unknown=[], excluded=[])
    report = dict(assets=[asset], checks=[check], scope="<station>", organization="Works",
                  metrics=dict(attributes=metric, modelLinks=dict(metric, numerator=0, known_denominator=0)),
                  model=dict(revision="G2", elements=[], bindings=[]))
    rule = dict(id=check["ruleId"], low=None, high=None, unit=None, length=4, codes=[], kind="asciiDigits")
    return report, dict(revision="R2", rules=[rule])


@pytest.mark.parametrize("english", [True, False])
def test_printable_requirements_and_business_identifiers(english):
    report, policy = sample()
    html = render_inspection(report, english, policy=policy).decode()
    values = (("Certificate", "Blocks issue if unmet", "Exact length 4", "Digits 0–9", "Record 2",
               "Recheck changed requirements", "Not applicable") if english else
              ("Сертификат", "Несоответствие блокирует выдачу", "Точная длина 4", "Цифры 0–9",
               "Запись 2", "повторите проверку", "Не применимо"))
    for text in (*values, "0002", "D-007", "P-101", "SN-19", "R2", "Pump &amp; motor",
                 "&lt;station&gt;", "&lt;author&gt;", "Site procedure"):
        assert text in html
    for text in ("internal-", "data/source.json", "asciiDigits", "blocking", "<station>", "<author>"):
        assert text not in html
    assert render_inspection(report, english).count(b"<table>") == 2


@pytest.mark.parametrize("english", [True, False])
def test_optional_and_excluded_records_keep_their_reason(english):
    report, policy = sample()
    check = report["checks"][0]
    check.update(applicability="optional", criticality="advisory", evidence="register", outcome="optional-empty",
                 locator=None, value=None, original=None, documentId=None, documentRevision=None, author=None)
    policy["rules"][0].update(length=None, kind="list", codes=["NC", "NO"])
    html = render_inspection(report, english, policy=policy).decode()
    for label in (("Advisory", "Register", "Optional field left blank") if english else
                  ("Рекомендация", "Реестр", "Необязательное поле не заполнено")):
        assert label in html
    assert "NC, NO" in html and "optional-empty" not in html and "advisory" not in html
    check.update(outcome="excluded", applicability="notApplicable", evidence="dataSheet")
    html = render_inspection(report, english, policy=policy).decode()
    assert ("Excluded" if english else "Исключено") + " · Site procedure" in html
    assert ("Data sheet" if english else "Технический паспорт") in html
    assert "notApplicable" not in html and "dataSheet" not in html


@pytest.mark.parametrize("status", [400, 401, 403, 404, 405, 409, 413, 415])
def test_refused_review_has_no_diagnostics_or_echo(status):
    for english in (True, False):
        html = render_refusal(status, english, "secret/item.json").decode()
        assert ("Review unavailable" if english else "Ведомость недоступна") in html
        assert "secret" not in html and ".json" not in html
        mismatch = render_refusal(409, english, "inspection.rule.evidence").decode()
        assert ("document type" if english else "Вид документа") in mismatch
        assert "inspection.rule.evidence" not in mismatch


def test_bound_training_history_keeps_machine_keys_in_the_record_only():
    scope = SimpleNamespace(case_id="SERVER-HO3", revision="AU-02", rule_version="STD-01")
    for project in ("HO-SYN-01", "0123456789abcdef" * 2, "Plant-240"):
        case = SimpleNamespace(project=project, scope=scope)
        for language in ("en", "ru"):
            label = case_label(case, language)
            assert all(key not in label for key in ("SERVER-HO3", "AU-02", "STD-01"))
            assert (project in label) == (project == "Plant-240")
            assert (case.project, scope.revision, scope.rule_version) == (project, "AU-02", "STD-01")
    scope.revision = "R4"
    assert "Plant-240" in case_label(case, "en") and "R4" in case_label(case, "ru")
