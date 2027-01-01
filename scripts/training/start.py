"""Run the local PC training project from any working directory."""
from pathlib import Path
from hashlib import sha256
import argparse
import os
import json
import shutil
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["verify", "open", "fresh", "repeat", "route", "replay", "reopen", "operating", "monthly", "access"])
    parser.add_argument("code", nargs="?", choices=["NPS", "KOT"])
    parser.add_argument("area", nargs="?", choices=["base", "customer", "owner", "operating", "supply", "monthly"])
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--model",type=Path)
    parser.add_argument("--pins",nargs=3,metavar=("A","B","REGISTRY"))
    parser.add_argument("--manual", action="store_true")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--stop-on-eof", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    for line in (root / "SHA256SUMS.txt").read_text(encoding="utf8").splitlines():
        expected, name = line.split("  ", 1)
        file = (root / name).resolve()
        if not file.is_relative_to(root) or sha256(file.read_bytes()).hexdigest() != expected:
            raise SystemExit("File mismatch / Изменён файл "+name)
    env = dict(os.environ, PYTHONPATH=str(root / "Server"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    if args.command == "access":
        if not args.work or args.code or args.area:
            parser.error("Specify only --work with a new directory for both projects")
        out = args.work.resolve()
        out.mkdir(parents=True)
        subprocess.run([sys.executable, "-B", str(root / "access_replay.py"), str(out)],
                       cwd=root, env=env, check=True)
        return
    if args.command == "monthly":
        if not args.code or not args.work:
            parser.error("Specify NPS or KOT and --work with a new directory")
        target = args.work.resolve()
        if args.audit or args.model or args.pins:
            if not (args.audit and args.model and args.pins):
                parser.error("Use --audit FOLDER --model IFC --pins SHA_A SHA_B SHA_REGISTRY")
            if target.is_relative_to(args.audit.resolve()):
                parser.error("Choose a separate folder")
            sys.path.insert(0,str(root / "Server"))
            from handover.project_import import stage
            target.mkdir(parents=True)
            entry,pin = stage(args.audit,args.model,dict(zip(("A","B","registry"),args.pins)),args.code,target/"inputs")
        else:
            entry = root / "projects" / args.code / "monthly" / args.code / "released/monthly.json"
            pin = sha256(entry.read_bytes()).hexdigest()
            target.mkdir(parents=True)
        subprocess.run([sys.executable,"-B",str(root / "monthly_replay.py"),".",str(target/"result"),args.code,
                        str(entry),pin],env=env,cwd=root,check=True)
        return
    if args.command == "operating":
        if not args.work:
            parser.error("Specify a new directory with --work")
        out = args.work.resolve()
        out.mkdir(parents=True)
        subprocess.run([sys.executable, "-B", str(root / "operating_replay.py"), ".", str(out)],
                       cwd=root,env=env,check=True)
        return
    if args.command == "reopen":
        if not args.code or not args.work or not args.sha256:
            parser.error("Supply the original code, --work directory and --sha256 for pins.json")
        workspace = args.work.resolve()
        entry = workspace / "inputs" / args.code / "approved/pins.json"
        if sha256(entry.read_bytes()).hexdigest() != args.sha256 or not all(
                (workspace / n).is_file() for n in ("accounts.sqlite","session.sqlite")):
            raise SystemExit("Mismatched or incomplete training workspace")
        sys.path.insert(0, str(root / "Server"))
        from handover.server_local import main as start
        sys.argv = ["server_local","serve","--auth-db",str(workspace / "accounts.sqlite"),
                    "--supply-state",str(workspace / "session.sqlite"),"--data-dir",str(workspace / "state"),
                    "--supply-audited","--supply-review",str(entry),"--supply-sha256",args.sha256,"--port","0"]
        start()
        return
    if args.command in ("route", "replay"):
        if not args.work or not args.code:
            parser.error("Specify NPS or KOT and --work with a new directory")
        base = root / "projects" / args.code / "supply" / args.code
        workspace = args.work.resolve()
        if args.command == "route" and (not args.audit or not args.sha256):
            parser.error("Specify --audit DIRECTORY --sha256 MANIFEST_PIN")
        if workspace.is_relative_to(base):
            parser.error("Choose a separate directory")
        workspace.mkdir(parents=True)
        source = workspace / "inputs" / args.code
        shutil.copytree(base, source, ignore=shutil.ignore_patterns("audit") if args.command == "route" else None)
        entry = source / "approved/pins.json"
        if args.command == "route":
            manifest = (args.audit / "SHA256SUMS.txt").read_bytes()
            if sha256(manifest).hexdigest() != args.sha256:
                raise SystemExit("Audit manifest mismatch")
            dst = source / "audit"
            dst.mkdir()
            lines = manifest.decode("utf-8-sig").splitlines()
            if sorted(line.split("  ",1)[1] for line in lines) != ["decisions.json","supply.json"]:
                raise SystemExit("Unexpected Audit file list")
            for line in lines:
                h, name = line.split("  ",1)
                blob = (args.audit / name).read_bytes()
                if sha256(blob).hexdigest() != h:
                    raise SystemExit("Changed Audit document")
                (dst / name).write_bytes(blob)
            (dst / "SHA256SUMS.txt").write_bytes(manifest)
            pins = json.loads(entry.read_bytes())
            pins["audit"] = args.sha256
            entry.write_text(json.dumps(pins,indent=2),encoding="utf8")
        pin = sha256(entry.read_bytes()).hexdigest()
        if args.manual:
            print("Reopen / Повторное открытие", subprocess.list2cmdline(["python","-B","start.py","reopen",args.code,
                  "--work",str(workspace),"--sha256",pin]),file=sys.stderr,flush=True)
            sys.path.insert(0, str(root / "Server"))
            from handover.auth import AuthStore
            from handover.server_local import main as start
            from getpass import getpass
            auth = AuthStore(workspace / "accounts.sqlite")
            for role in ("R13","R14","R15"):
                user = args.code+"-"+role
                auth.add_user(user,getpass(user+" · Password / Пароль: "),role="scoped")
            sys.argv = ["server_local","serve","--auth-db",str(auth.path),"--supply-state",str(workspace / "session.sqlite"),
                        "--data-dir",str(workspace / "state"),"--supply-audited","--supply-review",str(entry),
                        "--supply-sha256",pin,"--port","0"]
            start()
            return
        subprocess.run([sys.executable,"-B",str(root / "supply_replay.py"),".",str(workspace / "result"),
                        args.code,str(entry),pin],cwd=root,env=env,check=True)
        return
    if args.command == "repeat":
        if not args.work:
            parser.error("Use --work with a new directory")
        workspace = args.work.resolve()
        workspace.mkdir(parents=True)
        for name in ("base", "customer", "owner"):
            subprocess.run([sys.executable, "-B", str(root / (name+"_replay.py")), ".", str(workspace/name), "revoke"],
                           cwd=root, env=env, check=True)
        return
    if args.command == "verify":
        for project in sorted((root / "projects").glob("*/*/project.json")):
            subprocess.run([sys.executable, "-B", "-m", "handover.project_local", str(project.parent), "--mode", "verify"],
                           cwd=root / "Server", env=env, check=True)
        return
    if not args.area or not args.code:
        parser.error("Specify NPS or KOT and base, customer or owner")
    project = root / "projects" / args.code / args.area
    sys.path.insert(0, str(root / "Server"))
    from handover.project_local import main as open_project
    sys.argv = ["project_local", str(project), "--mode", args.command]
    if args.work:
        sys.argv.extend(["--work", str(args.work.resolve())])
    if args.stop_on_eof:
        sys.argv.append("--stop-on-eof")
    open_project()


if __name__ == "__main__":
    main()
