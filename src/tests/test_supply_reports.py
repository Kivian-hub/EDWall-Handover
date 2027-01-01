"""Small unit cases only. No external release, credential, or acceptance is generated."""
import csv
from io import StringIO
from types import SimpleNamespace
import pytest
from handover.intake import IntakeError
from handover.supply_registry import register_rows
from handover.supply_ds import verify_corrections
from handover.supply_personal import make_view


def sample():
    row = dict(ID="NPS-T000001", Тег="Tag-1", Класс="A", Модуль="M")
    row.update({f"A{i}":str(i) for i in range(1,9)})
    return [row,dict(row, ID="NPS-T000002",Тег="Tag-2")],[dict(row,Изделие="EQ-1")]


def test_unpaired_tag_is_kept_without_inventing_equipment():
    raw = register_rows("NPS",*sample())
    values = list(csv.DictReader(StringIO(raw.decode("utf-8-sig")),delimiter=";"))
    assert len(values)==2 and values[0]["Equipment.Изделие"]=="EQ-1"
    assert values[1]["Equipment.Изделие"]==""
    assert "passport" not in values[0]


@pytest.mark.parametrize("field,value",[("ID","KOT-T000001"),("ID","NPS-T000003"),("Тег","wrong"),
    ("Класс",""),("Модуль","X"),("A1",""),("A8"," ")])
def test_unbound_asset(field,value):
    tags,equipment = sample()
    equipment[0][field]=value
    with pytest.raises((PermissionError,IntakeError)):
        register_rows("NPS",tags,equipment)


def test_duplicate_assignment():
    tags,equipment = sample()
    with pytest.raises((PermissionError,IntakeError)):
        register_rows("NPS",tags,equipment+equipment)


@pytest.mark.parametrize("key",["id","field","value","document","page"])
def test_issue_must_target_the_exact_property(key):
    issues=[dict(id="T",field="A"+str(n),value="new",document="D",page=n) for n in range(1,4)]
    tables=dict(TagProps=[dict(ID=i["id"],Поле=i["field"],Номер="D",Значение="new",Лист=i["page"]) for i in issues],
                EqProps=[])
    verify_corrections(tables,issues,"B")
    issues[1][key]="foreign"
    with pytest.raises(PermissionError):
        verify_corrections(tables,issues,"B")
    with pytest.raises(PermissionError):
        verify_corrections(tables,[issues[0]]*3,"B")


@pytest.mark.parametrize("role,filters", [("R13",{"asset":"KOT-A001"}),("R14",{"company":"B"}),
                                           ("R15",{"project":"KOT"}),("R14",{"asOf":True})])
def test_saved_view_cannot_change_scope(role,filters):
    with pytest.raises(PermissionError):
        make_view(SimpleNamespace(),role,{},dict(id=role+"-X",filter=filters,columns=[]))
