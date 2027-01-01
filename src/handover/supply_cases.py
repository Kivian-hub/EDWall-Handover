"""Receive addressed CT cases, reconcile the asset owner's register and return checked deltas."""
from base64 import b64encode
from .supply_store import storage
from datetime import date, timedelta
from io import BytesIO
import json
from xml.etree import ElementTree as XML
from zipfile import ZipFile

from .addressed import digest, document
from .auth import _iso
from .epc_export import csv_bytes
from .epc_review import by_key, timestamp
from .epc_workflow import live, require_access
from .followup import encode
from .intake import exact_text
from .scoped import fingerprint
from .supply import Dossier, HEADING
from .supply_ds import read_table


def sheet(raw, name):
    """Read the known inline string / number format of the pinned 1.2 workbook."""
    with ZipFile(BytesIO(raw)) as z:
        require_access(sum(x.file_size for x in z.infolist()) < 50_000_000)
        book = XML.fromstring(z.read("xl/workbook.xml"))
        target, = [x for x in book.findall(".//{*}sheet") if x.get("name") == name]
        ref = target.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        rels = XML.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        filename, = [r.get("Target") for r in rels if r.get("Id") == ref]
        root = XML.fromstring(z.read(filename.lstrip("/") if filename.startswith("/") else "xl/"+filename))
    result, header = [], {}
    for row in root.findall(".//{*}row"):
        values = {}
        for cell in row.findall("{*}c"):
            column = cell.get("r").rstrip("0123456789")
            value = cell.findtext("{*}v") or ""
            require_access(cell.find("{*}f") is None and cell.get("t") in (None, "str", "n"))
            if value and cell.get("s") == "7" and cell.get("t") == "n":
                value = (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
            values[column] = value
        if not header:
            header = values
        elif values.get("A"):
            result.append({k: values.get(c, "") for c, k in header.items()})
    return result


def assets(raw):
    return [{("Период ТО" if k == "ТО, мес." else k): v for k, v in x.items()}
            for x in sheet(raw, "Активы")]


def compare(expected, received):
    base = by_key(expected, "Строка")
    prior = by_key(received, "Строка")
    require_access(len(base) == 48 and prior.keys() <= base.keys())
    changes = {}
    for row, current in base.items():
        require_access(list(current) == HEADING)
        seen = prior.get(row, {})
        delta = {k: dict(active=v, seen=seen.get(k)) for k, v in current.items() if not v or v != seen.get(k)}
        if delta:
            changes[row] = delta
    return changes


class Cases:
    steps = dict(readCases="R15", recordDifferences="R15", resolveCases="R15", handBack="R15",
                 receiveCases="R13", checkCases="R13", transmitCases="R13")

    def __init__(self, path, pin, auth):
        self.path, self.pin, self.auth = path, pin, auth
        self.project = path.parent.parent.name
        require_access(self.project in ("NPS", "KOT"))
        self.accounts = {r: self.project+"-"+r for r in ("R13", "R15")}
        self.roles = self.accounts
        self.managed = auth.has_account(self.project+"-R05")
        self.subject = dict(project=self.project, training=True, scopeSha256=pin, edition="CT17")
        self.load()
        self.base = {"sourceSha256": self.source}
        with storage(auth) as db, db:
            if self.managed:
                db.execute("CREATE TABLE IF NOT EXISTS intake_permission (pin TEXT, action TEXT, body BLOB, "
                           "checksum TEXT, PRIMARY KEY(pin,action))")
            db.execute("CREATE TABLE IF NOT EXISTS asset_cases(pin TEXT PRIMARY KEY, body BLOB, checksum TEXT)")
            db.execute("INSERT OR IGNORE INTO asset_cases VALUES(?,?,?)", (pin, encode([]), fingerprint([])))
            require_access(db.execute("SELECT pin FROM asset_cases").fetchall() == [(pin,)])

    def load(self):
        pins = Dossier.read(self.path, self.pin).decode("utf-8-sig").splitlines()
        lookup = {k: v for v, k in (s.split("  ", 1) for s in pins)}
        require_access(len(pins) == len(lookup))

        def source(name):
            return Dossier.read(self.path.parent / name, lookup[name])
        events = json.loads(source("events.json"))
        assigned = [x for x in events if x["target"] == self.accounts["R15"]]
        self.cases = {}
        self.receipts = {}
        anchors = {}
        for event in assigned:
            case_id = event["id"]
            name = "objects/"+case_id+".json"
            require_access(case_id.startswith(self.project+"-CT17-S") and case_id.endswith("-EAM")
                           and "/" not in case_id and chr(92) not in case_id and event["artifact"] == name)
            envelope = document(source(name), name)
            item = envelope["record"]
            receipt = event["receipt"]
            require_access(event["sha256"] == lookup[name] == receipt["current"]["manifestSha256"]
                           and receipt["status"] == "applied" and event["receiverRead"] is True
                           and receipt["projectId"] == envelope["project"] == self.project
                           and receipt["current"]["packageId"] == item["id"] == case_id
                           and receipt["recipientId"] == envelope["recipient"] == item["assignedTo"] == self.accounts["R15"]
                           and item["detectedBy"] == event["actor"] == envelope["sender"] == self.project+"-R09"
                           and item["reviewer"] == self.accounts["R13"] and envelope["training"] is True
                           and item["kind"] == "EAM" and item["phase"] == "issued" and item["acceptance"] is False)
            for entry in item["before"]:
                require_access(anchors.setdefault(entry["path"], entry["sha256"]) == entry["sha256"])
            self.cases[item["row"]] = item
            self.receipts[case_id] = dict(id=receipt["operationId"], sourceSha256=event["sha256"],
                                           actor=event["actor"], at=receipt["recordedAt"])
        require_access(len(self.cases) == len(assigned) == 19)
        folder = self.path.parent.parent / "baseline"
        self.source = anchors["11_Roles/Supply/Supply.xlsx"]
        self.original = anchors["11_Roles/Supply/EAM.csv"]
        self.workbook = Dossier.read(folder/"11_Roles/Supply/Supply.xlsx", self.source)
        self.eam = Dossier.read(folder/"11_Roles/Supply/EAM.csv", self.original)
        expected = assets(self.workbook)
        delivery = by_key(sheet(self.workbook, "Поставки"), "Строка")
        received = read_table(self.eam)
        self.delta = compare(expected, received)
        self.previous = by_key(received, "Строка")
        require_access(set(self.cases) == set(self.delta))
        self.current = by_key(expected, "Строка")
        for row, item in self.cases.items():
            x = delivery[row]
            require_access(item["observed"]["changes"] == self.delta[row] and
                           [item[k] for k in ("objectId", "tag", "equipment", "supplier", "contract", "module")] ==
                           [x[k] for k in ("ID", "Тег", "Изделие", "Поставщик", "Договор", "Модуль")])
        self.held = [k for k, v in self.current.items() if not all(v.values())]
        self.revised = csv_bytes([HEADING] + [list(r.values()) for r in expected if all(r.values())])

    def derive(self, events, data, at):
        action = list(self.steps)[len(events)]
        actor = self.accounts[self.steps[action]]
        require_access(data["action"] == action and data["subject"] == self.subject and exact_text(data["reason"])
                       and exact_text(data["requestId"]) and set(data) == {"subject", "requestId", "action", "reason"}
                       and all(e["request"]["requestId"] != data["requestId"] for e in events))
        if events:
            require_access(timestamp(events[-1]["at"]) <= timestamp(at))
        proof = dict(before=self.original, source=self.source, count=48, imported=0, issueAllowed=False)
        if action == "readCases":
            proof["receipts"] = self.receipts
        if action == "recordDifferences":
            proof["changes"] = self.delta
        if action == "resolveCases":
            proof["decisions"] = [dict(id=r["id"]+"-R15", project=self.project, caseId=r["id"], row=k,
                objectId=r["objectId"], tag=r["tag"], equipment=r["equipment"], actor=actor, role="R15",
                at=at, time=at, reason=data["reason"], training=True, productionApproval=False,
                serial=self.current[k]["Заводской номер"], sourceSha256=self.source, before=self.original,
                prior=r["observed"]["changes"], status="held" if k in self.held else "corrected",
                accepted=None if k in self.held else self.current[k]["Актив"],
                rejected=r["observed"]["changes"].get("Актив", {}).get("seen"),
                fields=self.current[k], assignedTo=r["reviewer"], after=digest(self.revised),
                waitingFor=r["id"].removesuffix("EAM")+"OP" if k in self.held else None)
                for k,r in self.cases.items()]
        if len(events) >= 2:
            proof.update(after=digest(self.revised), held=self.held, eligible=len(self.current)-len(self.held))
        if action in ("receiveCases", "checkCases", "transmitCases"):
            proof["sender"] = self.accounts["R15"]
            proof["decisionsSha256"] = fingerprint(events[2]["proof"]["decisions"])
        if action in ("checkCases", "transmitCases"):
            changes = compare(assets(self.workbook), read_table(self.revised))
            require_access(set(changes) == set(self.held) and actor != events[2]["actor"])
            proof.update(fullRecheck=True, checked=len(self.current),
                         disposition="partial" if changes else "rechecked")
        if action == "transmitCases":
            proof.update(recipient=self.project+"-R09", followUp=[self.cases[k]["id"] for k in self.held])
        return dict(action=action, id=self.project+"-HO-"+action+"-"+fingerprint([data, at])[:14],
                    at=at, actor=actor, previous=fingerprint(events), request=data, proof=proof)

    def request(self, token, at, data):
        user = self.auth.resolve_session(token, at=at)
        require_access(self.managed or user in self.accounts.values())
        role = "R15" if user == self.accounts["R15"] else "R13"
        with storage(self.auth) as db, db:
            db.execute("BEGIN IMMEDIATE")
            require_access(live(db, user) and self.auth.resolve_session(token, at=at) == user)
            if self.managed:
                from .supply_intake import access
                response = access(db, self, user, at, data)
                if response is not None:
                    return response
            require_access(user in self.accounts.values())
            self.load()
            body, checksum = db.execute("SELECT body,checksum FROM asset_cases WHERE pin=?", (self.pin,)).fetchone()
            require_access(digest(body) == checksum)
            events = json.loads(body)
            for n, event in enumerate(events):
                require_access(live(db, event["actor"]) and timestamp(event["at"]) <= at
                               and event == self.derive(events[:n], event["request"], event["at"]))
            if role == "R13" and len(events) < 4:
                require_access(data == {"action": "view"})
                return dict(phase="waiting", account=user, subject=self.subject, actions=[], pendingReview=True)
            if data == {"action": "view"}:
                return dict(phase="cases", account=user, subject=self.subject, events=events,
                            register=[dict(row=k, source=v, old=self.previous.get(k, {}),
                                           receipt=self.receipts.get(self.cases.get(k, {}).get("id")),
                                           changes=self.delta.get(k, {}), held=k in self.held)
                                      for k,v in self.current.items()],
                            actions=[a for j,(a,r) in enumerate(self.steps.items()) if r == role and j == len(events)],
                            gaps=[dict(rowId=k, objectId=x["objectId"], criteria=list(self.delta[k]),
                                       reported=str(self.delta[k]), expected=x["expected"]) for k,x in self.cases.items()],
                            held=self.held, issueAllowed=False)
            action = data["action"]
            if action in ("exportCases", "caseArchive"):
                require_access(role == "R13" and len(events) == len(self.steps)
                               and data == {"action": action, "subject": self.subject})
                decisions = events[2]["proof"]["decisions"]
                key, = [r for r in decisions if r["row"] == self.project+"-S001"]
                outputs = {"events.json": encode(events), "decisions.json": encode(decisions),
                           "resolution.json": encode(key), "eam-reviewed.csv": self.revised,
                           "restrictions.json": encode(events[-1]["proof"])}
                if action == "caseArchive":
                    from .supply_intake import archive_with_inventory
                    return archive_with_inventory(self.project+"-review.zip", outputs)
                return {name: b64encode(raw).decode() for name, raw in outputs.items()}
            require_access(self.steps.get(action) == role)
            for e in events:
                if e["action"] == action:
                    require_access(e["request"] == data)
                    return dict(event=e, replayed=True)
            require_access(len(events) < len(self.steps))
            result = self.derive(events, data, _iso(at))
            events.append(result)
            db.execute("UPDATE asset_cases SET body=?,checksum=? WHERE pin=?", (encode(events), fingerprint(events), self.pin))
            return dict(event=result, replayed=False)
