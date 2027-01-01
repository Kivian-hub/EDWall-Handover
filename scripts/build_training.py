"""Package offline Handover projects and the replay client. Never include local accounts."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from hashlib import sha256
import argparse
import json
import shutil
import subprocess
import sys

AREAS = {"base": "baseline", "customer": "customer", "owner": "cases", "operating":"operating", "supply":"audited","monthly":"monthly"}


def pin(file):
    return sha256(file.read_bytes()).hexdigest()


def include(source, target):
    target.parent.mkdir(exist_ok=True, parents=True)
    with target.open("xb") as out:
        out.write(source.read_bytes())


def project(root, code, area, original, results):
    directory = root / "projects" / code / area
    baseline = original / code / "baseline"
    supply = baseline / "11_Roles/Supply"
    customer = baseline / "11_Roles/DS/R14"
    issued = original / code / "flow"
    manifest = (issued if area == "owner" else baseline) / "SHA256SUMS.txt"
    files = [manifest]
    if area == "monthly":
        month = original / code / "released"
        manifest = month / "monthly.json"
        files = [manifest, month / "V3.ifc"]
        for area_name in ("A","B","registry"):
            folder = month / area_name
            files.append(folder / "SHA256SUMS.txt")
            for line in files[-1].read_text(encoding="utf-8-sig").splitlines():
                h,name = line.split("  ",1)
                file = folder / name
                if not file.resolve().is_relative_to(folder.resolve()) or pin(file)!=h:
                    raise ValueError(name)
                files.append(file)
    if area in ("operating","supply"):
        manifest = original / code / ("grounds" if area=="operating" else "approved") / "pins.json"
        files = [manifest,baseline/"SHA256SUMS.txt",baseline/"07_3D"/(code+".ifc")]
        extra = ["exchange","prior","owner"]
        if area=="supply":
            extra.extend(["operating","audit"])
            files.append(original / code / "grounds/pins.json")
        for scope in extra:
            folder = original / code / scope
            files.append(folder/"SHA256SUMS.txt")
            for line in files[-1].read_text(encoding="utf-8-sig").splitlines():
                h,name = line.split("  ",1)
                file = folder / name
                if not file.resolve().is_relative_to(folder.resolve()) or pin(file) != h:
                    raise ValueError(name)
                files.append(file)
        for company in ("V01","V02"):
            files.extend(supply / company / doc for doc in ("Register.xlsx","Operating.pdf"))
    if area in ("owner", "base", "operating", "supply"):
        files.extend([supply / "Supply.xlsx", supply / "EAM.csv"])
    if area in ("customer", "base", "operating", "supply"):
        files.extend(customer / name for name in ("Calendar.csv", "Comments.csv", "Responses.csv"))
    if area == "base":
        files.append(baseline / "07_3D" / (code+".ifc"))
    if area == "customer":
        for period in ("2026-09-30", "2026-10-31", "2026-11-30"):
            files.extend(sorted((customer / period / "A").glob("*.csv")))
    if area == "owner":
        files.extend([issued / "events.json", *sorted((issued / "objects").glob("*-EAM.json"))])
    for file in files:
        include(file, directory / file.relative_to(original))
    saved = results / area / code / "session.sqlite"
    include(saved, directory / "session.sqlite")
    pins = {file.relative_to(directory).as_posix(): pin(file) for file in sorted(directory.rglob("*")) if file.is_file()}
    plan = dict(project=code, training=True, profile=AREAS[area], files=pins,
                entry=manifest.relative_to(original).as_posix())
    (directory / "project.json").write_text(json.dumps(plan, indent=2), encoding="utf8")
    subprocess.run([sys.executable, "-I", "-B", "-c",
                    "import sys;sys.path.insert(0,'.');from handover.project_local import main;main()",
                    str(directory), "--mode", "verify"], cwd=root / "Server", check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("server", "inputs", "results", "target"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    root = args.target.resolve()
    root.mkdir()
    shutil.copytree(args.server, root / "Server", ignore=shutil.ignore_patterns("__pycache__", "*.sqlite", "*.pyc"))
    for code in ("NPS", "KOT"):
        for area in AREAS:
            project(root, code, area, args.inputs, args.results)
    client = Path(__file__).resolve().parent / "training"
    for name in ("start.py", "project_service.py", "access_replay.py", "base_replay.py", "customer_replay.py", "owner_replay.py", "supply_replay.py", "monthly_replay.py", "operating_replay.py", "README.md"):
        include(client / name, root / name)
    (root / "SHA256SUMS.txt").write_bytes("".join(pin(p)+"  "+p.relative_to(root).as_posix()+"\n"
                                       for p in sorted(root.rglob("*")) if p.is_file()).encode())
    archive = root.with_suffix(".zip")
    with ZipFile(archive, "x", ZIP_DEFLATED) as z:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(root))
    with ZipFile(archive) as z:
        if z.testzip():
            raise ValueError("Invalid archive")
    print(archive, pin(archive), archive.stat().st_size)


if __name__ == "__main__":
    main()
