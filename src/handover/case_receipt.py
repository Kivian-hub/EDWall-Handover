"""Receive a pinned set of procurement findings without importing any prior account or decision."""
import json
import re
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from .addressed import digest
from .intake import unique_members, reject_constant
from .epc_workflow import require_access as check
from .supply import Dossier

INDEX = "SHA256SUMS.txt"
SOURCES = ("11_Roles/Supply/Supply.xlsx", "11_Roles/Supply/EAM.csv")


def unpack(raw, project):
    check(project in ("NPS", "KOT") and len(raw) <= 2*1024**2)
    try:
        with ZipFile(BytesIO(raw)) as archive:
            names = archive.namelist()
            check(len(names) == len(set(names)) == 21 and {"events.json", INDEX} <= set(names))
            check(sum(info.file_size for info in archive.infolist()) <= 8*1024**2)
            for name in set(names)-{"events.json", INDEX}:
                match = re.fullmatch("objects/"+project+r"-CT17-S([0-9]{3})-EAM\.json", name)
                check(match and 1 <= int(match[1]) <= 48)
            files = {name:archive.read(name) for name in names}
    except (BadZipFile, RuntimeError) as error:
        raise ValueError("Invalid ZIP") from error
    manifest = files[INDEX].decode("utf-8-sig").splitlines()
    check(len(manifest) == 20 and set(manifest) == {
        digest(data)+"  "+key for key,data in files.items() if key != INDEX})
    events = json.loads(files["events.json"].decode("utf8"), object_pairs_hook=unique_members,
                        parse_constant=reject_constant)
    check(isinstance(events, list) and len(events)==19)
    check({e["artifact"] for e in events} == set(names)-{"events.json", INDEX})
    for event in events:
        check(event["target"]==project+"-R15" and event["actor"]==project+"-R09"
              and event["receiverRead"] is True and event["artifact"]=="objects/"+event["id"]+".json"
              and digest(files[event["artifact"]])==event["sha256"])
    return files


def reopen_cases(work, plan, expected):
    folder = work/"notices"/plan["project"]
    raw = Dossier.read(folder/"received.zip", expected)
    files = unpack(raw, plan["project"])
    for name,data in files.items():
        Dossier.read(folder/"notices"/name, digest(data))
    for name in SOURCES:
        Dossier.read(folder/"baseline"/name, plan["files"]["baseline/"+name])
    return folder/"notices"/INDEX, digest(files[INDEX])


def receive_cases(work, project, plan, user, raw, expected):
    code = plan["project"]
    check(plan["training"] is True and plan["profile"]=="baseline" and plan.get("originalsOnly") is True
          and code in ("KOT","NPS") and user==code+"-R15" and digest(raw)==expected)
    if (work/"notices").exists():
        return (*reopen_cases(work, plan, expected), True)
    files = unpack(raw, code)
    with TemporaryDirectory(dir=work) as tmp:
        stage = Path(tmp)
        folder = stage/"notices"/code
        (folder/"notices"/"objects").mkdir(parents=True)
        (folder/"received.zip").write_bytes(raw)
        for name,value in files.items():
            (folder/"notices"/name).write_bytes(value)
        for name in SOURCES:
            target = folder/"baseline"/name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(Dossier.read(project/"baseline"/name, plan["files"]["baseline/"+name]))
        reopen_cases(stage, plan, expected)
        (stage/"notices").rename(work/"notices")
    return (*reopen_cases(work, plan, expected), False)
