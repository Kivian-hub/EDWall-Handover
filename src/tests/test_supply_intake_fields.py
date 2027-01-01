"""Keep the original issued request reproducible and use the complete current findings."""
import pytest

from handover.supply_intake import identify


@pytest.mark.parametrize("fields", [["Период ТО"], ["Период ТО", "Критичность"]])
def test_same_empty_values_are_reported_on_return(fields):
    original = {"Строка":"S", **{k:"" for k in fields}}
    anchor = dict(identity=dict(rowId="S",tagId="T",eq="E",tag="T",supplier="V",system="A"),
                  oldDelivery={"OP":""}, oldAsset={k:v for k,v in original.items() if k!="Строка"})
    base = dict(anchors=[anchor],originalEam=[original],
                periods=[{"missing":[dict(rowId="S",eam=fields,reasons=["OP"])]}])
    historical, = identify(base,legacy=True)
    current, = identify(base)
    assert historical["eam"] == []
    assert current["eam"] == fields
    assert dict(current,eam=[]) == historical

