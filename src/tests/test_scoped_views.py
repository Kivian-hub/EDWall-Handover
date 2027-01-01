import pytest


def test_chart_points_reference_only_their_contributing_rows():
    from handover.supply_personal import sources_for
    rows=[dict(classId="P",rowId="1"),dict(classId="V",rowId="2"),dict(classId="P",rowId="3")]
    assert sources_for("R15-G20-1","P",rows)==[0,2]
    assert sources_for("R14-G19-3","A",[{"Требование":"B"},{"Требование":"A"}])==[1]
    assert sources_for("R14-G19-2","Q2",[dict(period="Q1"),dict(period="Q2"),dict(period="Q3")])==[0,1]
    assert sources_for("R13-G18-3","October",[dict(date="September"),dict(date="October")])==[1]


def test_grouping_keeps_indices_and_checks_the_field():
    from handover.supply_personal import group_rows
    rows=[dict(classId="P"),dict(classId="V"),dict(classId="P")]
    assert group_rows(rows,"classId")==[dict(value="P",indices=[0,2]),dict(value="V",indices=[1])]
    with pytest.raises(PermissionError):
        group_rows(rows,"missing")


def test_personal_link_invalid_after_reinstatement_or_user_switch():
    from handover.supply_personal import verify_link
    pin=dict(subject=dict(project="NPS"),actor="NPS-R13",name="issue",result="a"*64,id="saved")
    verify_link(pin,pin["subject"],pin)
    for other in (dict(actor="NPS-R14"),dict(subject=dict(project="KOT")),dict(result="b"*64)):
        with pytest.raises(PermissionError):
            verify_link(dict(pin,**other),pin["subject"],pin)
    with pytest.raises(PermissionError):
        verify_link(pin,dict(project="NPS",accessId="new"),pin)
