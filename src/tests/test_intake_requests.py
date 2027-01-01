from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile
import pytest
from handover.supply_intake import export_requests, permit


def test_export_is_linked_to_the_four_existing_events():
    events={k:dict(action=k,actor="actor",request={"reason":"Сверка"}) for k in ("inspect","refer","inspectKey","referKey")}
    with pytest.raises(PermissionError):
        export_requests("Site",dict(list(events.items())[:-1]))
    result=export_requests("Site",events)
    with ZipFile(BytesIO(b64decode(result["content"]))) as z:
        assert len(z.namelist())==5
        for line in z.read("SHA256SUMS.txt").decode().splitlines():
            pin,name=line.split("  ")
            assert sha256(z.read(name)).hexdigest()==pin
            assert json.loads(z.read(name))==events[name[:-5]]


def test_manager_approval_precedes_application_and_receipt():
    assert permit("Site-R05","Site",[])=="consent"
    assert permit("Site-R17","Site",[]) is None
    assert permit("Site-R17","Site",["consent"])=="enable"
    assert permit("Other-R17","Site",["consent"]) is None
    assert permit("Site-R13","Site",["consent"]) is None
    assert permit("Site-R05","Site",["consent","enable"]) is None
    with pytest.raises(PermissionError):
        permit("Site-R17","Site",["enable"])


def test_manager_profile_only_exists_in_a_complete_initial_review(tmp_path):
    from handover.enrol import create_accounts
    from handover.auth import AuthStore
    auth = AuthStore(tmp_path/"profiles.db")
    roles = ["R13","R15","R17","R05"]
    for actors,mode in [(roles,False),(["R05"],True),(["R13","R15","R05"],True)]:
        with pytest.raises(PermissionError):
            create_accounts(auth,"NPS",actors,initial_review=mode)
    result = create_accounts(auth,"NPS",roles,initial_review=True)
    assert all(not auth.capabilities(name) for name in result)
