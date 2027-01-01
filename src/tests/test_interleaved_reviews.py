import pytest
from handover.supply_current import review_log


def entry(n):
    item=dict(id="NPS-I"+str(n),before="1"*64,sha256="2"*64,source="input")
    one=dict(role="R01",actor="NPS-R01",ref="book",project="NPS",id="A"+str(n),items=[item],count=1,
             evidence="a"*64,action="answer",status="answered",at="2026-11-01T12:00:00Z",target=str(n))
    two=dict(one,actor="NPS-R02",role="R02",id="B"+str(n),action="recheck",status="verified",parent=one["id"])
    return one,two


def test_pairs_by_prior_receipt_even_if_other_authors_have_answered():
    a,b=entry(1)
    c,d=entry(2)
    assert review_log("NPS",[a,c,d,b],"book",{"input":"2"*64})["NPS-I1"]["recheck"]=="B1"
    for invalid in ([a,c,b,b],[b,a,c,d],[a,c,d,dict(b,parent="A2")],[a,c,b,dict(d,target="1")]):
        with pytest.raises(PermissionError):
            review_log("NPS",invalid,"book",{"input":"2"*64})
