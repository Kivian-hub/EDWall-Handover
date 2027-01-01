"""Receive the original, separately issued packages before starting a fresh local review."""
from datetime import datetime, timezone
from email.parser import BytesParser
from email.policy import default
from html import escape
from http.server import HTTPServer
from io import BytesIO
from pathlib import Path
import json
import logging
import re
import traceback
from tempfile import TemporaryDirectory
import time
from zipfile import BadZipFile, ZipFile

from .addressed import digest, document, is_digest
from .audit_receipt import receive, reopen
from .enrol import Operator
from .local_window import words
from .epc_workflow import require_access as check
from .followup import encode
from .supply import Dossier
from .supply_exchange import Exchange

INDEX="SHA256SUMS.txt"
GROUNDS={"exchange":"Procurement package · Комплект закупок (ZIP)","prior":"Handover requests · Запросы на передачу (ZIP)","owner":"Asset review · Решения владельца активов (ZIP)"}
PROFILES={
    "operating":("R15","exchange",GROUNDS),
    "audited":("R13","audit",{**GROUNDS,"R15":"Asset check · Сверка активов (JSON)","R13":"Readiness check · Проверка готовности (JSON)",
                             "audit":"Audit delivery · Принятая поставка Audit (JSON)"}),
    "monthly":("R13","registry",{"registry":"Audit register · Реестр Audit (ZIP)","A":"Data sheets A · Ведомости A (ZIP)","B":"Data sheets B · Ведомости B (ZIP)",
                                 "model":"Approved model · Утверждённая модель (IFC)","sheets":"Audit references · Ссылки Audit (JSON)","audit":"Audit delivery · Принятая поставка Audit (JSON)"})
}
LIMIT=64*1024**2


def extract(raw,dest):
    check(0<len(raw)<=LIMIT)
    try:
        with ZipFile(BytesIO(raw)) as archive:
            names=archive.namelist()
            check(1<len(names)<=512 and len(set(n.casefold() for n in names))==len(names) and INDEX in names)
            check(sum(v.file_size for v in archive.infolist())<=128*1024**2)
            for n in names:
                check(all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]{0,127}",s) and
                          not s.endswith(("."," ")) and not re.fullmatch(
                              r"(?:CON|PRN|AUX|NUL|LPT\d|COM\d)(?:\..*)?",s,re.I) for s in n.split("/")))
            files={n:archive.read(n) for n in names}
    except (BadZipFile,RuntimeError) as error:
        raise ValueError("Invalid archive") from error
    lines=files[INDEX].decode("utf-8-sig").splitlines()
    check(len(lines)==len(files)-1 and set(lines)=={digest(v)+"  "+k for k,v in files.items() if k!=INDEX})
    for key,content in files.items():
        path=dest/key
        check(path.resolve().is_relative_to(dest.resolve()))
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as f:
            f.write(content)
    return digest(files[INDEX])


def put(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as f:
        f.write(raw)
    return digest(raw)


def inventory(dest,files):
    lines="".join(put(dest/name,raw)+"  "+name+"\n" for name,raw in sorted(files.items()))
    return put(dest/INDEX,lines.encode())


def grounds(root,plan,dest,inputs):
    names={}
    for name,pin in plan["files"].items():
        if name.startswith("baseline/"):
            raw=Dossier.read(root/name,pin)
            put(dest/name,raw)
            names[name.removeprefix("baseline/")]=pin
    manifests=dict(baseline=names[INDEX])
    for name in GROUNDS:
        manifests[name]=extract(inputs[name],dest/name)
    entry=dest/"grounds/pins.json"
    pin=put(entry,encode(dict(training=True,project=plan["project"],manifests=manifests)))
    Exchange(entry,pin)
    return entry,pin


def monthly(dest,site,inputs):
    from .supply_current import Current
    top=dest/"monthly"
    folders={k:extract(inputs[k],top/k) for k in ("A","B","registry")}
    model=put(top/"V3.ifc",inputs["model"])
    entry=top/"pins.json"
    pins={k:put(top/(k+".json"),inputs[k]) for k in ("sheets","audit")}
    pin=put(entry,encode(dict(project=site,folders=folders,ifc=model,training=True,receipts=pins)))
    Current(entry,pin)
    return entry,pin


def approved(base,dest,inputs,pin):
    operating=inventory(dest/"operating",{k+".json":inputs[k] for k in ("R13","R15")})
    entry=dest/"inbound/pins.json"
    basis=put(entry,encode(dict(training=True,project=dest.name,grounds=pin,operating=operating)))
    files={p.relative_to(base).as_posix():digest(p.read_bytes()) for p in dest.rglob("*") if p.is_file()}
    plan=dict(training=True,project=dest.name,files=files,profile="audited",entry=entry.relative_to(base).as_posix())
    check(basis==files[plan["entry"]])
    target=base/"accept"
    target.mkdir()
    path,pin,repeat=receive(target,base,plan,dest.name+"-R13",inputs["audit"],digest(inputs["audit"]))
    check(not repeat and reopen(target,plan)==(path,pin))
    return path,pin


def restore(work,plan,profile,expected):
    base=work/"incoming"
    receipt=document(Dossier.read(base/"receipt.json",(work/"intake.sha256").read_text("ascii")),"receipt")
    role,key,fields=PROFILES[profile]
    site=plan["project"]
    check(receipt["project"]==site and receipt["profile"]==profile and receipt["actor"]==site+"-"+role
          and receipt["basis"]==plan["files"][plan["entry"]] and receipt["originals"][key]==expected
          and set(receipt["originals"])==set(fields) and receipt["productionApproval"] is False)
    for name,h in receipt["originals"].items():
        Dossier.read(base/"originals"/name,h)
    path=(base/receipt["entry"]).resolve()
    check(path.is_relative_to(base.resolve()) and path.parent.parent.name==site)
    Dossier.read(path,receipt["sha256"])
    return path,receipt["sha256"],receipt


def accept(work,root,plan,profile,user,expected,inputs):
    role,key,fields=PROFILES[profile]
    site=plan["project"]
    check(plan["training"] is True and plan["originalsOnly"] is True and site in ("NPS","KOT")
          and user==site+"-"+role and set(inputs)==set(fields) and is_digest(expected)
          and digest(inputs[key])==expected and all(0<len(x)<=LIMIT for x in inputs.values()))
    target=work/"incoming"
    pins={name:digest(raw) for name,raw in inputs.items()}
    if target.exists():
        _,_,prior=restore(work,plan,profile,expected)
        check(prior["originals"]==pins)
        return prior,True
    with TemporaryDirectory(dir=work) as tmp:
        base=Path(tmp)/"incoming"
        dest=base/site
        for name,raw in inputs.items():
            put(base/"originals"/name,raw)
        if profile=="monthly":
            entry,pin=monthly(dest,site,inputs)
        else:
            entry,pin=grounds(root,plan,dest,inputs)
            if profile=="audited":
                entry,pin=approved(base,dest,inputs,pin)
        receipt=dict(actor=user,project=site,profile=profile,training=True,productionApproval=False,
                     entry=entry.relative_to(base).as_posix(),sha256=pin,originals=pins,
                     basis=plan["files"][plan["entry"]],at=datetime.now(timezone.utc).isoformat())
        stamp=put(base/"receipt.json",encode(receipt))
        put(Path(tmp)/"intake.sha256",stamp.encode("ascii"))
        restore(Path(tmp),plan,profile,expected)
        base.rename(target)
        (Path(tmp)/"intake.sha256").rename(work/"intake.sha256")
    return receipt,False


def file_label(title):
    en, ru = title.split(" · ", 1)
    label, sep, tail = ru.rpartition(" (")
    return words(en, label) + sep + tail if sep else words(en, ru)


class Intake(Operator):
    @staticmethod
    def receipt_rows(profile, originals):
        fields = PROFILES[profile][2]
        return "".join(f"<p>{file_label(fields[key])} · SHA-256 · {escape(pin)}</p>"
                       for key, pin in originals.items())


    def form(self,error=""):
        role,key,fields=PROFILES[self.server.profile]
        title_by_profile = {
            "operating": "Operating instructions · Инструкции по эксплуатации",
            "audited": "Delivery approved by Audit · Принятая поставка Audit",
            "monthly": "Monthly delivery · Ежемесячная поставка",
        }
        recipient = {"R13": "Handover coordinator · Координатор передачи",
                     "R15": "Asset owner · Владелец активов"}[role]
        items="".join(f'<p><label>{file_label(title)} <input type="file" name="{name}" required></label></p>'
                      for name,title in fields.items())
        self.page(f"""<h2>{words("Verify incoming files","Проверка входящих файлов")}</h2>
<p>{escape(self.server.project)} · {file_label(title_by_profile[self.server.profile])}</p>
<p>{file_label(recipient)}</p>
<p>{file_label(fields[key])} · SHA-256 · {self.server.expected}</p>{error}
<form method="post" enctype="multipart/form-data" autocomplete="off">
<p><label>{words("Username","Пользователь")} <input name="user" required></label></p>
<p><label>{words("Password","Пароль")} <input type="password" name="password" required></label></p>
{items}<button name="verb" value="verify">{words("Verify and receive","Проверить и получить")}</button></form>""")

    def do_GET(self):
        if not self.valid():
            return self.send_error(403)
        self.form()

    def do_POST(self):
        s=self.server
        if not self.valid() or self.headers.get_all("Origin")!=["http://"+s.host]:
            return self.send_error(403)
        try:
            length=int(self.headers.get("Content-Length","0"))
            check(0<length<=LIMIT and self.headers.get_content_type()=="multipart/form-data")
            header=("Content-Type: "+self.headers["Content-Type"]+"\r\n\r\n").encode("ascii")
            message=BytesParser(policy=default).parsebytes(header+self.rfile.read(length))
            parts=list(message.iter_parts())
            check(not message.defects and all(not x.is_multipart() for x in parts))
            values={x.get_param("name",header="content-disposition"):x.get_payload(decode=True) for x in parts}
            check(len(parts)==len(values))
            verb=values.pop("verb")
            if verb==b"open":
                check(not values and s.confirmed)
                restore(s.work,s.plan,s.profile,s.expected)
                s.done=True
                return self.page("<h2>"+words("Verified","Проверено")+"</h2>")
            check(verb==b"verify")
            user=values.pop("user").decode()
            check(user==s.project+"-"+PROFILES[s.profile][0] and s.auth.authenticate(user,values.pop("password").decode()))
            receipt,repeat=accept(s.work,s.root,s.plan,s.profile,user,s.expected,values)
        except (PermissionError,ValueError,KeyError,TypeError,AttributeError,OSError,RecursionError,IndexError) as error:
            trace=traceback.extract_tb(error.__traceback__)
            logging.warning("Incoming delivery refused at %s",[(frame.name,frame.lineno) for frame in trace[-5:]])
            self.form('<p role="alert">' + words("Review the recipient, files, revisions and project.",
                                                     "Проверьте получателя, файлы, редакции и проект.") + '</p>')
            return
        s.confirmed=True
        label=words("Already received","Получено ранее") if repeat else words("Received","Получено")
        rows=self.receipt_rows(s.profile, receipt["originals"])
        self.page(f"""<h2>{label}</h2><p>{escape(user)} · {receipt['at']}</p>{rows}
<form method="post" enctype="multipart/form-data"><button name="verb" value="open">{words("Open","Открыть")}</button></form>
<a href="/">{words("Receive again","Повторить получение")}</a>""")


def receive_set(auth,root,work,plan,profile,expected):
    with HTTPServer(("127.0.0.1",0),Intake) as server:
        server.host="127.0.0.1:"+str(server.server_port)
        server.auth,server.root,server.work,server.plan=auth,root,work,plan
        server.project,server.profile,server.expected=plan["project"],profile,expected
        server.done=server.confirmed=False
        server.deadline,server.timeout=time.monotonic()+900,1
        print(json.dumps(dict(incoming="http://"+server.host+"/")),flush=True)
        while not server.done and time.monotonic()<server.deadline:
            server.handle_request()
        check(server.done)
