"""Run a transportable local training project from a verified Server distribution."""
from argparse import ArgumentParser
from pathlib import Path
from getpass import getpass
import json
import sys
import sqlite3
from contextlib import closing

from .addressed import digest, document
from .auth import AuthStore
from .epc_workflow import require_access
from .server_local import main as launch
from .supply import Dossier

PROFILES = {"baseline": (["R13", "R15"], "--supply-baseline"),
            "customer": (["R14"], "--supply-customer"),
            "monthly": (["R13", "R14"], "--supply-monthly"),
            "audited": (["R13", "R14", "R15"], "--supply-audited"),
            "operating": (["R15", "R13"], "--supply-operating"),
            "cases": (["R15", "R13"], "--supply-cases"),
            "ds": (["R13", "R14"], "--supply-ds"),
            "supply": (["R13", "R14", "R15"], None)}


def local(root, relative):
    path = (root/relative).resolve()
    require_access(path.is_relative_to(root))
    return path


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--mode", choices=["open", "fresh", "verify"], default="open")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--enrol-window", action="store_true", help="First-use form for fresh local training accounts")
    parser.add_argument("--receive-audit", action="store_true", help="Bind R13's verified Audit download at first use")
    parser.add_argument("--receive-cases", action="store_true", help="Receive R15's addressed Hub supply ZIP at first use")
    parser.add_argument("--receive-set", choices=("operating","audited","monthly"),
                        help="Verify original downloads in a new receiving workspace")
    parser.add_argument("--stop-on-eof", action="store_true")
    parser.add_argument("--port", default=0, type=int)
    args = parser.parse_args()
    if args.enrol_window and args.mode != "fresh":
        parser.error("Use the enrolment window only with --mode fresh and a new --work folder.")
    root = args.directory.resolve()
    plan = document((root/"project.json").read_bytes(), "project")
    code = plan["project"]
    require_access(code in ("NPS", "KOT") and plan["training"] is True)
    roles, option = PROFILES[plan["profile"]]
    if args.receive_audit and (not args.enrol_window or plan["profile"] != "audited"):
        parser.error("Receiving Audit requires a fresh audited project and the enrolment window.")
    for rel, pin in plan["files"].items():
        Dossier.read(local(root, rel), pin)
    source = local(root, plan["entry"])
    saved = local(root, "session.sqlite")
    originals = plan.get("originalsOnly") is True
    if args.receive_set and (not originals or plan["profile"]!="baseline" or not args.enrol_window
                             or args.receive_cases or args.receive_audit):
        parser.error("Receiving a set requires first use with the original baseline and enrolment window.")
    if args.receive_cases and (not args.enrol_window or not originals or plan["profile"] != "baseline"):
        parser.error("Receiving Hub supply findings requires a fresh baseline and the enrolment window.")
    if originals:
        require_access(not saved.exists() and "session.sqlite" not in plan["files"]
                       and source.is_file() and plan["entry"] in plan["files"])
        if plan["profile"] == "baseline":
            from .supply_original import primary
            require_access(primary(source,plan["files"][plan["entry"]])["project"] == code)
            roles = [*roles, "R05", "R17"]
    else:
        with closing(sqlite3.connect(saved.as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
            require_access(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
            require_access(not db.execute("SELECT name FROM sqlite_master WHERE name LIKE 'auth_%'").fetchall())
    if args.mode == "verify":
        print(json.dumps(dict(project=code, profile=plan["profile"], files=len(plan["files"]),
                              saved=None if originals else digest(saved.read_bytes()), verified=True)))
        return
    work = (args.work or root/"local").resolve()
    require_access(work != root and work != source.parent)
    if args.mode == "fresh" and work.exists():
        parser.error("Choose a new --work directory for a fresh run.")
    if originals and args.mode == "open":
        require_access((work/"session.sqlite").is_file() and (work/"accounts.sqlite").is_file())
    if originals and args.mode == "fresh":
        require_access(args.enrol_window)
    work.mkdir(exist_ok=True, parents=True)
    state = work/"session.sqlite"
    designation=work/"delivery.json"
    selection=args.receive_set
    if designation.exists():
        delivery=document(designation.read_bytes(),"delivery")
        selection=delivery["profile"]
        require_access(args.mode=="open" and selection in ("operating","audited","monthly"))
    if selection:
        require_access(originals and plan["profile"]=="baseline")
        roles,option=PROFILES[selection]
    active_pin = plan["files"][plan["entry"]]
    receipt_pin = work/"audit.sha256"
    cases_pin = work/"cases.sha256"
    if args.receive_audit:
        receipt_pin.touch(exist_ok=False)
    if args.receive_cases:
        cases_pin.touch(exist_ok=False)
    if not state.exists() and args.mode == "open" and not receipt_pin.exists() and not cases_pin.exists():
        with state.open("xb") as out:
            out.write(Dossier.read(saved, plan["files"]["session.sqlite"]))
    auth = AuthStore(work/"accounts.sqlite")
    if originals and args.mode == "open":
        require_access(all(auth.has_account(code+"-"+role) for role in roles))
    if args.enrol_window:
        from .enrol import enrol_window
        expected = enrol_window(auth, code, roles + (["R17"] if (selection or plan["profile"]) == "audited" else []),
                                incoming=args.receive_audit or args.receive_cases or bool(selection),
                                initial_review=originals and not selection and plan["profile"]=="baseline")
        if selection:
            delivery=dict(profile=selection,pin=expected)
            designation.write_text(json.dumps(delivery),encoding="utf8")
        if args.receive_audit:
            receipt_pin.write_text(expected, encoding="ascii")
        if args.receive_cases:
            cases_pin.write_text(expected, encoding="ascii")
    if selection:
        from .delivery_set import receive_set, restore
        require_access(not cases_pin.exists() and not receipt_pin.exists())
        if args.enrol_window:
            receive_set(auth,root,work,plan,selection,delivery["pin"])
        source,active_pin,_=restore(work,plan,selection,delivery["pin"])
    if cases_pin.exists() or (work/"notices").exists():
        from .audit_receipt import receive_window
        from .case_receipt import reopen_cases
        from .addressed import is_digest
        expected = cases_pin.read_text(encoding="ascii").strip()
        require_access(originals and plan["profile"] == "baseline" and is_digest(expected))
        if not (work/"notices").exists():
            receive_window(auth, root, work, plan, expected, cases=True)
        source, active_pin = reopen_cases(work, plan, expected)
        option = "--supply-cases"
    if receipt_pin.exists() or (work/"received").exists():
        from .audit_receipt import reopen, receive_window
        from .addressed import is_digest
        expected = receipt_pin.read_text(encoding="ascii").strip()
        require_access(plan["profile"] == "audited" and is_digest(expected))
        if not (work/"received").exists():
            receive_window(auth, root, work, plan, expected)
        source, active_pin = reopen(work, plan)
        require_access(document(Dossier.read(source, active_pin), "receipt")["receipt"]["fileSha256"] == expected)
    for role in roles:
        user = code+"-"+role
        if not auth.has_account(user):
            auth.add_user(user, getpass(user+" · new local training password / новый учебный пароль: "), role="scoped")
    sys.argv = ["server_local", "serve", "--auth-db", str(auth.path), "--data-dir", str(work/"state"),
                "--supply-review", str(source), "--supply-sha256", active_pin,
                "--supply-state", str(state), "--port", str(args.port)]
    if option:
        sys.argv.append(option)
    if args.stop_on_eof:
        sys.argv.append("--stop-on-eof")
    launch()


if __name__ == "__main__":
    try:
        main()
    except (PermissionError, KeyError, ValueError, OSError, sqlite3.Error):
        raise SystemExit("Project cannot be opened. Check files and access. / Проверьте файлы проекта и доступ.")
