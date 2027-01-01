"""Stage independently pinned releases. Only the live service can make a decision."""
from pathlib import Path
from .addressed import digest
from .epc_workflow import require_access
from .supply_exchange import Files
from .supply_current import Current
from .supply import Dossier
import json


def stage(source, model, pins, project, target):
    require_access(project in ("NPS","KOT") and set(pins)=={"A","B","registry"})
    registry = Files(source/"registry",pins["registry"])
    m = registry.json("manifest")
    require_access(m["projectCode"]==project)
    ifc = m["inputs"]["07_3D/"+project+".ifc"]
    raw_model = Dossier.read(model,ifc)
    entry = target/project/"released/monthly.json"
    root = entry.parent
    root.mkdir(parents=True)
    for part,h in pins.items():
        files = Files(source / ("registry" if part=="registry" else "december/"+part),h)
        for name in files.pins:
            dst = root/part/name
            require_access(dst.resolve().is_relative_to((root/part).resolve()))
            dst.parent.mkdir(exist_ok=True,parents=True)
            with dst.open("xb") as handle:
                handle.write(files.raw(name))
        (root/part/"SHA256SUMS.txt").write_bytes(Dossier.read(files.index,h))
    (root/"V3.ifc").write_bytes(raw_model)
    config = dict(project=project,training=True,folders={n:pins[n] for n in ("A","B","registry")},ifc=ifc)
    entry.write_text(json.dumps(config,indent=2),encoding="utf8")
    pin = digest(entry.read_bytes())
    Current(entry,pin).verify()
    return entry,pin
