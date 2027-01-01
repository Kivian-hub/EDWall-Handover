from io import BytesIO
from zipfile import ZipFile
import pytest
from handover.addressed import digest


def make(name="out.csv",value=b"abc",pin=None):
    raw=BytesIO()
    with ZipFile(raw,"w") as z:
        z.writestr(name,value)
        z.writestr("SHA256SUMS.txt",(pin or digest(value))+"  "+name+"\n")
    return raw.getvalue()


def test_set_preserves_zip_inventory(tmp_path):
    from handover.delivery_set import extract
    raw=make("a/1.csv")
    pin=extract(raw,tmp_path/"original")
    assert digest((tmp_path/"original/SHA256SUMS.txt").read_bytes())==pin
    assert (tmp_path/"original/a/1.csv").read_bytes()==b"abc"


@pytest.mark.parametrize("name",["../outside","a/../../x","a\\b","file:stream","/x","a//z","trailing."])
def test_set_requires_regular_relative_entries(tmp_path,name):
    from handover.delivery_set import extract
    with pytest.raises(PermissionError):
        extract(make(name),tmp_path/"target")
    assert not (tmp_path/"target").exists()


def test_set_rejects_content_mismatch(tmp_path):
    from handover.delivery_set import extract
    with pytest.raises(PermissionError):
        extract(make(pin="f"*64),tmp_path/"target")
    assert not (tmp_path/"target").exists()
