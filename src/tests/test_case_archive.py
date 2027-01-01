"""The recipient must preserve the original bytes and the names of addressed files."""
from base64 import b64decode
from io import BytesIO
from zipfile import ZipFile

import pytest


def test_download_keeps_exact_files():
    from handover.supply_intake import archive_with_inventory
    from handover.addressed import digest
    files = {"events.json": b"[]\n", "eam-reviewed.csv": b"x;y\r\n"}
    packet = archive_with_inventory("KOT-review.zip", files)
    assert packet == archive_with_inventory("KOT-review.zip", files)
    assert packet["name"] == "KOT-review.zip"
    with ZipFile(BytesIO(b64decode(packet["content"]))) as archive:
        assert set(archive.namelist()) == {*files, "SHA256SUMS.txt"}
        assert archive.read("SHA256SUMS.txt") == "".join(
            digest(value)+"  "+name+"\n" for name,value in sorted(files.items())).encode()
        for name,value in files.items():
            assert value == archive.read(name)


@pytest.mark.parametrize("name", ["objects/KOT-CT17-S001-EAM.json", "../events.json", "objects/NPS-CT17-S000-EAM.json"])
def test_reject_other_names(name):
    from handover.case_receipt import unpack
    from handover.supply_intake import archive_with_inventory
    packet = archive_with_inventory("input.zip", {"events.json": b"[]", name: b"{}"})
    with pytest.raises((ValueError, PermissionError)):
        unpack(b64decode(packet["content"]), "NPS")
