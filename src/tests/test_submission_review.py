from datetime import datetime, timedelta, timezone
import json

import pytest

from handover.followup import feedback, review_passport
from handover.intake import IntakeError
from handover.submissions import relation_checks, submission_counts


def test_only_dispatched_packages_in_denominator():
    rows = [{"Факт выдачи": "", "Решение заказчика от": "", "Состояние": "Черновик"},
            {"Факт выдачи": "2026-09-02", "Решение заказчика от": "2026-09-03", "Состояние": "Возвращён"}]
    assert submission_counts(rows, "2026-09-01")["acceptedShare"] is None
    assert submission_counts(rows, "2026-09-02")["pending"] == 1
    assert submission_counts(rows, "2026-09-03")["returnedShare"] == 1


def test_missing_link_is_not_one_of_existing_bad_links():
    tags = [{"ID": "T", "Тег": "A"}]
    links = [{"ID": "T", "Тег": "A", "Номер": "D", "Редакция": rev, "Лист": "1", "ID связи": rev}
             for rev in ("00", "01")]
    table = dict(Tags=tags, DocTag=links, DocDoc=[], TagTag=[])
    pages = {("D", "00"): 1, ("D", "01"): 1}
    result = relation_checks(table, pages)
    assert result["unsupportedShare"] == 0 and result["missingReplacements"] == [("T", "D", "01", "00")]
    replacement = {"ID": "T", "Общий объект": "A", "Документ 1": "D", "Документ 2": "D",
                   "Вид связи": "Заменяет", "Редакция 1": "01", "Редакция 2": "00",
                   "Основание": "Листы 1 и 1", "ID связи": "R"}
    table["DocDoc"].append(replacement)
    assert not relation_checks(table, pages)["missingReplacements"]
    replacement["Основание"] = "Листы 1 и 2"
    assert relation_checks(table, pages)["unsupportedShare"] == 1 / 3


def test_unknown_relations_block_full_export_and_returns_preserve_source():
    refs = {flow: dict(projectId="local", packageId="pin-"+flow, revision="01")
            for flow in ["E04", "E16", "E17"]}
    data = dict(project="A", standardProjectId="local", installation="match",
                origin=dict(references=refs, snapshotSha256="a"*64, snapshot={}),
                position=dict(objectId="obj", revision="01", tag="T", classId="C", globalId="guid"),
                values=[dict(slot=f"A{i}", propertyId=f"p{i}", document="D", edition="01", unit=None,
                             sha256="b"*64, decisionId="ref", page=1) for i in range(1, 9)])
    at = datetime(2026, 12, 30, tzinfo=timezone.utc)
    with pytest.raises(PermissionError):
        review_passport(data, at=at, full_access=False)
    decision = review_passport(data, at=at, full_access=True)
    assert not decision["releaseAllowed"]
    assert decision["metrics"]["attributes"]["numerator"] == 8
    assert decision["metrics"]["relations"]["denominator"] is None
    for purpose, source in (("E18", "E16"), ("E19", "E17"), ("E24", "E04")):
        kw = dict(actor="reviewer", owner="recipient", at=at, due=at+timedelta(days=1),
                  reason="verify the amended profile", slot="A3")
        raw, files = feedback(data, purpose, **kw)
        assert json.loads(raw)["inputs"] == [refs[source]]
        assert json.loads(files["data/detail.json"])["parent"] == refs[source]
        with pytest.raises(IntakeError):
            feedback(data, purpose, **dict(kw, owner="reviewer"))

