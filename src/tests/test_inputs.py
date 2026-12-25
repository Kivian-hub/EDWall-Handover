"""Synthetic evidence for HO-1. No legacy delivery is an EDWall approval."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "legacy/impact-1.2/Tectum-Impact-1.2"


def rows(revision, kind="equipment"):
    with (ROOT / "sample/inputs" / revision / (kind + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def test_disappeared_and_conflicting_are_not_approved():
    first, second = ({r["entity_id"]: r for r in rows(v)} for v in ("R1", "R2"))
    assert [first[i]["tag"] for i in first.keys() - second.keys()] == ["P-103"]
    assert first["EQ-01"]["power"] == "" and second["EQ-01"]["power"] == "90"
    load, = rows("R2", "loads")
    motor = second[load["motor_id"]]
    assert motor["tag"] == "M-101"
    assert (motor["power"], load["power"], load["unit"]) == ("160", "110", "kW")
    findings = json.loads((ROOT / "contracts/wire/findings-R2/data/payload.json").read_bytes())
    cases = {row["subject"]: row for row in findings["cases"]}
    assert cases["EQ-04"]["state"] == "absent_pending_review"
    assert cases[load["row_id"]]["state"] == "new"
    assert cases["EQ-01"]["state"] == "corrected"
    assert findings["decisions"] == []


def test_training_package_inventory():
    for folder in sorted((ROOT / "contracts/wire").iterdir()):
        info = json.loads((folder / "manifest.json").read_bytes())
        assert info["projectId"] == "PS-01" and info["files"]
        for member in info["files"]:
            path = (folder / member["path"]).resolve()
            assert path.is_relative_to(folder.resolve())
            data = path.read_bytes()
            assert (len(data), hashlib.sha256(data).hexdigest()) == (member["bytes"], member["sha256"])
