"""Receive an independently pinned Audit release into a new private workspace."""
from datetime import datetime, timezone
from email.parser import BytesParser
from email.policy import default
from http.server import HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import time

from .addressed import digest, document, is_digest
from .enrol import Operator
from .local_window import words
from .epc_workflow import require_access as check
from .followup import encode
from .supply import Dossier
from .supply_audited import validate_audit, verified_owner
from .supply_exchange import Exchange, Files


def reopen(work, plan):
    folder = work / "received" / plan["project"]
    entry = folder / "approved/pins.json"
    check(entry.resolve().is_relative_to(work.resolve()))
    pin = (work / "received/receipt.sha256").read_text(encoding="ascii").strip()
    check(is_digest(pin))
    refs = document(Dossier.read(entry, pin), "intake")
    receipt = refs["receipt"]
    check(receipt["basis"] == plan["files"][plan["entry"]] and refs["project"] == plan["project"]
          and receipt["actor"] == plan["project"]+"-R13" and receipt["productionApproval"] is False)
    files = Files(folder/"audit", refs["audit"])
    raw = files.raw("received.json")
    check(digest(raw) == receipt["fileSha256"])
    content = document(raw, "Audit")
    for name in ("decisions.json","supply.json"):
        check(encode(content[name]) == files.raw(name))
    return entry, pin


def receive(work, project, plan, user, raw, expected):
    code = plan["project"]
    check(plan["training"] is True and plan["profile"] == "audited" and code in ("NPS", "KOT"))
    check(user == code+"-R13" and is_digest(expected) and 0 < len(raw) <= 2*1024**2 and digest(raw) == expected)
    data = document(raw, "Audit")
    check(set(data) == {"decisions.json", "supply.json"})
    target = work / "received"
    if target.exists():
        path, pin = reopen(work, plan)
        check(document(Dossier.read(path, pin), "receipt")["receipt"]["fileSha256"] == expected)
        return path, pin, True
    source = (project / plan["entry"]).resolve()
    check(source.is_relative_to(project.resolve()) and source.parent.parent.name == code)
    basis = plan["files"][plan["entry"]]
    refs = document(Dossier.read(source, basis), "grounds")
    check(refs["project"] == code and refs["training"] is True)
    with TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp) / "received"
        dest = folder / code
        for rel, pin in plan["files"].items():
            parts = Path(rel).parts
            if len(parts)<3 or parts[0]!=code or parts[1] not in {
                    "baseline","exchange","owner","prior","grounds","operating"}:
                continue
            src, dst = (project/rel).resolve(), (folder/rel).resolve()
            check(src.is_relative_to(project.resolve()) and dst.is_relative_to(dest.resolve())
                  and ".." not in parts)
            dst.parent.mkdir(exist_ok=True, parents=True)
            with dst.open("xb") as out:
                out.write(Dossier.read(src, pin))
        order = Exchange(dest/"grounds/pins.json", refs["grounds"])
        verified_owner(order, Files(dest/"operating", refs["operating"]), refs["grounds"])
        validate_audit(order, data["decisions.json"], data["supply.json"])
        audit = dest / "audit"
        audit.mkdir()
        files = {name:encode(value) for name,value in data.items()}
        files["received.json"] = raw
        for name, value in files.items():
            (audit/name).write_bytes(value)
        manifest = "".join(f"{digest(files[name])}  {name}\n" for name in sorted(files)).encode()
        (audit/"SHA256SUMS.txt").write_bytes(manifest)
        receipt = dict(actor=user, basis=basis, fileSha256=expected, productionApproval=False,
                       at=datetime.now(timezone.utc).isoformat(), release=data["decisions.json"]["history"][-1]["id"])
        entry = dest/"approved/pins.json"
        entry.parent.mkdir()
        package = encode(dict(project=code, training=True, grounds=refs["grounds"], operating=refs["operating"],
                              audit=digest(manifest), receipt=receipt))
        entry.write_bytes(package)
        (folder/"receipt.sha256").write_text(digest(package), encoding="ascii")
        reopen(Path(tmp), plan)
        folder.rename(target)
    return (*reopen(work, plan), False)


class ReceiptWindow(Operator):
    def form(self, error=""):
        if self.server.cases:
            title = words("Receive procurement package", "Получение комплекта закупок")
            role = words("Asset owner", "Владелец активов")
            document = words("Procurement package", "Комплект закупок")
            extension = ".zip"
        else:
            title = words("Receive Audit release", "Получение выдачи Audit")
            role = words("Handover coordinator", "Координатор передачи")
            document = words("Audit download", "Выгрузка Audit")
            extension = ".json"
        self.page(f"""<h2>{title}</h2><p>{role}</p>
<p>{words("Training transfer. Keep the source file and its history.", "Учебная передача. Сохраните исходный файл и его историю.")}</p>{error}
<form method="post" enctype="multipart/form-data" autocomplete="off">
<p><label>{words("Username","Имя пользователя")} <input name="user" required></label></p>
<p><label>{words("Password","Пароль")} <input type="password" name="password" required></label></p>
<p><label>{document} <input type="file" name="file" accept="{extension}" required></label></p>
<button>{words("Receive and verify","Получить и сверить")}</button></form>""")

    def do_GET(self):
        if not self.valid():
            return self.send_error(403)
        self.form()

    def do_POST(self):
        if not self.valid() or self.headers.get_all("Origin") != ["http://"+self.server.host]:
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            check(0 < size <= 2*1024**2+8192 and self.headers.get_content_type()=="multipart/form-data")
            header = ("Content-Type: "+self.headers["Content-Type"]+"\r\n\r\n").encode("ascii")
            msg = BytesParser(policy=default).parsebytes(header+self.rfile.read(size))
            parts = list(msg.iter_parts())
            check(len(parts)==3 and not msg.defects and all(not p.is_multipart() for p in parts))
            fields = {p.get_param("name", header="content-disposition"):p.get_payload(decode=True) for p in parts}
            user = fields["user"].decode()
            if self.server.cases:
                from .case_receipt import receive_cases as accept
                role = "-R15"
            else:
                accept, role = receive, "-R13"
            check(user == self.server.project+role and self.server.auth.authenticate(user, fields["password"].decode()))
            _, _, prior = accept(self.server.work, self.server.root, self.server.plan, user,
                                 fields["file"], self.server.expected)
        except (KeyError, ValueError, OSError, TypeError, AttributeError, RecursionError, IndexError):
            self.form('<p role="alert">' + words("Check the recipient, original file, checksum and project.",
                                                     "Проверьте получателя, исходный файл, контрольную сумму и проект.") + '</p>')
            return
        self.server.done = True
        label = words("Already received", "Получено ранее") if prior else words("Received", "Получено")
        count = "19 / 19" if self.server.cases else "48 / 48"
        self.page(f"<h2>{label} · {count}</h2><p>{user}</p><p>SHA-256 · {self.server.expected}</p>")


def receive_window(auth, root, work, plan, expected, *, cases=False):
    with HTTPServer(("127.0.0.1",0), ReceiptWindow) as server:
        server.host = "127.0.0.1:" + str(server.server_port)
        server.auth, server.root, server.plan, server.work = auth, root, plan, work
        server.expected, server.project = expected, plan["project"]
        server.cases = cases
        server.deadline, server.done, server.timeout = time.monotonic()+600, False, 1
        print(json.dumps(dict(incoming="http://"+server.host+"/")), flush=True)
        while not server.done and time.monotonic() < server.deadline:
            server.handle_request()
        check(server.done)
