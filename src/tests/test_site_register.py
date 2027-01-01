import pytest

from handover.intake import IntakeError
from handover.passport_register import instance_at
from handover.site_register import site_register


def test_history_replacement_and_overlap():
    pos = dict(project="P", objectId="T", tag="P-1", classId="C")
    first = dict(pos, instanceId="one", equipment="EQ", serial="S1", author="inspector",
                 reason="sheet", sourceSha256="a"*64, until="2026-11-01")
    first["from"] = "2026-09-01"
    second = dict(first, instanceId="two", serial="S2", until=None)
    second["from"] = first["until"]
    assert instance_at([first, second], pos, "2026-10-31") == first
    assert instance_at([first, second], pos, "2026-11-01") == second
    with pytest.raises(IntakeError):
        instance_at([dict(first, until=None), second], pos, "2026-11-01")


def test_unseen_is_not_a_measured_difference():
    asset = {str(k): "value" for k in range(10)}
    record = dict(project="P", id="one", objectId="T", scope="A", tag="P-1", equipment="EQ",
                  asset=asset, eam={**asset, "1": "other"}, design=["P-1", 0, 0, 0], actual=["P-1", 1, 0, 0],
                  inspected="2026-10-01", confirmed="2026-11-02", resolved="2026-11-01",
                  obligations=dict.fromkeys(("PS", "OP", "EX"), "2026-09-01"))

    def result(date):
        return site_register([record], ["one"], project="P", as_of=date)

    assert result("2026-09-30")["uninspected"] == ["one"]
    assert result("2026-09-30")["deviations"] == []
    assert result("2026-10-01")["deviations"] == ["one"]
    assert result("2026-10-01")["subsystems"] == {"A": False}
    final = result("2026-11-02")
    assert final["deviations"] == ["one"] and final["counts"] == [1, 0]
    assert final["rows"][0]["eamDifferences"] == ["1"]
    with pytest.raises(IntakeError):
        site_register([record], ["one", "two"], project="P", as_of="2026-11-02")

