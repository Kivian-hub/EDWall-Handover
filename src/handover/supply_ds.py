"""Recipient checks for one explicitly presented DS party. No November draft is addressable."""
from .supply_store import storage
from base64 import b64encode
import json
from collections import Counter
from csv import DictReader
from io import StringIO
import re

from .addressed import digest, document, is_digest
from .supply import Dossier
from .auth import _iso
from .supply_chain import check_chain
from .epc_review import by_key, timestamp
from .epc_workflow import live, require_access
from .epc_export import archive
from .followup import encode
from .intake import exact_text, require
from .scoped import fingerprint

TABLES = ("Tags", "Equipment", "TagProps", "EqProps", "DocTag", "TagTag", "DocDoc")


def read_table(raw):
    reader = DictReader(StringIO(raw.decode("utf-8-sig")), delimiter=";")
    require(reader.fieldnames and len(reader.fieldnames) == len(set(reader.fieldnames)),
            "INVALID_RECORD", "header")
    rows = list(reader)
    require(rows and all(None not in r and None not in r.values() for r in rows), "INVALID_RECORD", "csv")
    return rows


def check_tables(code, party, raw, counts, pages, edition="03"):
    package = code + "-DS-202612-" + edition + "-" + party
    require(party in ("A", "B") and set(raw) == set(TABLES), "INCOMPLETE_SET", package)
    tables = {k: read_table(raw[k]) for k in TABLES}
    for name, rows in tables.items():
        require(len(rows) == counts[name] and all(x["Пакет"] == package and x["Подрядчик"] == party
                for x in rows), "WRONG_TARGET", name)
    tags = by_key(tables["Tags"], "ID")
    equipment = by_key(tables["Equipment"], "ID")
    names = by_key(tables["Tags"], "Тег")
    by_key(tables["Tags"], "GlobalId")
    by_key(tables["Equipment"], "Изделие")
    require(len(tags) == 20 and set(tags) == set(equipment)
            and all(i.startswith(code+"-T") and t["Тег"] == equipment[i]["Тег"]
                    and t["Модуль"] == equipment[i]["Модуль"] for i, t in tags.items()),
            "INPUT_MISMATCH", "equipment")

    def source(number, revision, page):
        require(number.startswith(code+"-") and 0 < int(page) <= pages.get(number+"@"+revision, 0),
                "MISSING_APPROVAL_EVIDENCE", number)
    for key, field, idx in (("TagProps", "Тег", tags), ("EqProps", "Изделие", equipment)):
        lines = tables[key]
        require(Counter((r["ID"], r["Поле"]) for r in lines) == Counter(
            (i, f"A{n}") for i in idx for n in range(1, 9)), "INCOMPLETE_SET", key)
        for r in lines:
            require(idx[r["ID"]][field] == r[field] and r["Редакция"] == "03" and exact_text(r["Значение"]),
                    "INPUT_MISMATCH", key)
            source(r["Номер"], r["Редакция"], r["Лист"])
    by_key(tables["DocTag"] + tables["TagTag"] + tables["DocDoc"], "ID связи")
    refs = set()
    for r in tables["DocTag"]:
        require(r["ID"] in tags and tags[r["ID"]]["Тег"] == r["Тег"], "INPUT_MISMATCH", "DocTag")
        source(r["Номер"], r["Редакция"], r["Лист"])
        refs.add((r["ID"], r["Номер"], r["Редакция"]))
    for r in tables["TagTag"]:
        require(r["Откуда"] in names and r["Куда"] in names and r["Откуда"] != r["Куда"]
                and names[r["Откуда"]]["ID"] == r["ID отправителя"], "INPUT_MISMATCH", "TagTag")
        source(r["Номер"], r["Редакция"], r["Лист"])
    replaced = set()
    for r in tables["DocDoc"]:
        require(r["ID"] in tags and r["Общий объект"] == tags[r["ID"]]["Тег"], "INPUT_MISMATCH", "DocDoc")
        match = re.fullmatch(r"Листы (\d+) и (\d+)", r["Основание"])
        require(match is not None, "INVALID_RECORD", "pages")
        for i in (1, 2):
            source(r[f"Документ {i}"], r[f"Редакция {i}"], match[i])
        if r["Вид связи"] == "Заменяет":
            require(r["Документ 1"] == r["Документ 2"] and r["Редакция 1"] > r["Редакция 2"],
                    "WRONG_TARGET", "supersedes")
            replaced.add((r["ID"], r["Документ 1"], r["Редакция 1"], r["Редакция 2"]))
    for i, number, rev in refs:
        revisions = sorted({v for tag, doc, v in refs if tag == i and doc == number})
        require(all((i, number, new, prior) in replaced for prior, new in zip(revisions, revisions[1:])),
                "INCOMPLETE_SET", "supersedes")
    require(party != "A" or len(replaced) >= 2, "INCOMPLETE_SET", "history")
    return tables


def verify_corrections(tables,corrections,party):
    require_access(len(corrections)==(3 if party=="B" else 0))
    keys = set()
    for issue in corrections:
        field = issue["field"]
        matches = [(kind,r) for kind in ("TagProps","EqProps") for r in tables[kind]
                   if r["ID"]==issue["id"] and r["Поле"]==field and r["Номер"]==issue["document"]
                   and r["Значение"]==issue["value"] and str(r["Лист"])==str(issue["page"])]
        require_access(len(matches)==1)
        key = (matches[0][0],issue["id"],field)
        require_access(key not in keys)
        keys.add(key)


class DSReview:
    """One party per named workspace. A decision never grants access to the other party."""

    def __init__(self, path, pin, auth):
        self.path, self.pin, self.auth = path, pin, auth
        self.policy = document(Dossier.read(path, pin), "party")
        policy = self.policy
        code, party = policy["project"], policy["party"]
        self.project = code
        self.package = code + "-DS-202612-03-" + party
        self.subject = dict(project=code, package=self.package, scopeSha256=pin, training=True)
        self.accounts = {r: code+"-"+r for r in ("R13", "R14")}
        require_access(policy["package"] == self.package and policy["training"] is True
                       and code in ("NPS", "KOT") and party in ("A", "B"))
        self.raw = self.files()
        self.tables = check_tables(code, party, self.raw, policy["counts"], policy["pages"])
        gate = policy["approval"]
        require_access(gate["project"] == code and gate["package"] == self.package
                       and gate["training"] is True and gate["actor"] == code+"-R05" and gate["accepted"] is True
                       and gate["inputs"] == policy["hashes"] and is_digest(gate["auditSha256"])
                       and len(policy["corrections"]) == (3 if party == "B" else 0))
        self.submitted = check_chain(policy["flow"], code, policy["previousSha256"],
                                     fingerprint(policy["hashes"]), self.package)
        require_access(timestamp(gate["at"]) >= timestamp(self.submitted))
        verify_corrections(self.tables,policy["corrections"],party)
        self.blob = archive({k+".csv": v for k, v in self.raw.items()})
        with storage(auth) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS ds_review(pin TEXT PRIMARY KEY, state BLOB, checksum TEXT)")
            db.execute("INSERT OR IGNORE INTO ds_review VALUES(?,?,?)", (pin, encode([]), fingerprint([])))
            require_access(db.execute("SELECT pin FROM ds_review").fetchall() == [(pin,)])

    def files(self):
        Dossier.read(self.path, self.pin)
        return {k: Dossier.read(self.path.with_name(k+".csv"), self.policy["hashes"][k+".csv"]) for k in TABLES}

    def request(self, token, at, data):
        user = self.auth.resolve_session(token, at=at)
        require_access(user in self.accounts.values())
        role = "R13" if user == self.accounts["R13"] else "R14"
        with storage(self.auth) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.files()
            require_access(live(db, user) and self.auth.resolve_session(token, at=at) == user
                           and timestamp(self.policy["approval"]["at"]) <= at)
            raw, pin = db.execute("SELECT state,checksum FROM ds_review WHERE pin=?", (self.pin,)).fetchone()
            require_access(digest(raw) == pin)
            events = json.loads(raw)
            require_access(len(events)<=2)
            for n,ev in enumerate(events):
                actor = self.accounts[("R13","R14")[n]]
                require_access(ev["subject"] == self.subject and ev["actor"]==actor and live(db,actor)
                               and ev["action"]==("presentDS","decideDS")[n] and ev["previous"]==fingerprint(events[:n])
                               and timestamp(self.policy["approval"]["at"] if not n else events[0]["at"])<=timestamp(ev["at"])<=at
                               and ev["input"]["subject"]==self.subject and ev["input"]["archiveSha256"]==digest(self.blob)
                               and ev["evidence"]["files"]==self.policy["hashes"]
                               and ev["evidence"]["release"]==self.policy["approval"]["auditSha256"]
                               and ev["evidence"]["status"]==ev["input"].get("outcome","presented"))
            if role == "R14":
                require_access(bool(events))
            action = data["action"]
            allowed = {"R13": "presentDS", "R14": "decideDS"}
            index = 0 if role == "R13" else 1
            if data == {"action": "view"}:
                return dict(phase="ds", role=role, account=user, subject=self.subject,
                            events=events, actions=[allowed[role]] if len(events) == index else [],
                            corrections=self.policy["corrections"], counts=self.policy["counts"],
                            hashes=self.policy["hashes"], archiveSha256=digest(self.blob),
                            tags=self.tables["Tags"], evidence=self.policy["approval"], operationalTransfer=False)
            require_access(data["subject"] == self.subject)
            if action == "report":
                require_access(len(events)==2 and set(data)=={"action","subject"})
                return dict(actor=user,subject=self.subject,events=events,approval=self.policy["approval"],
                            inputs=self.policy["hashes"],counts=self.policy["counts"],
                            corrections=self.policy["corrections"],archiveSha256=digest(self.blob),
                            training=True,productionApproval=False)
            if action == "download":
                require_access(set(data) == {"action", "subject", "name", "sha256"}
                               and data["name"] == self.package+".zip" and data["sha256"] == digest(self.blob))
                return dict(name=data["name"], sha256=digest(self.blob), content=b64encode(self.blob).decode())
            require_access(action == allowed[role] and exact_text(data["reason"]) and exact_text(data["requestId"])
                           and data["archiveSha256"] == digest(self.blob))
            fields = {"action", "reason", "subject", "requestId", "archiveSha256"}
            if index:
                fields.add("outcome")
                require_access(data["outcome"] in ("accepted", "rejected"))
            require_access(set(data) == fields)
            if len(events) > index:
                require_access(events[index]["input"] == data)
                return dict(event=events[index], replayed=True)
            require_access(len(events) == index and all(e["input"]["requestId"] != data["requestId"] for e in events))
            event = dict(id=self.package+"-"+action, subject=self.subject, actor=user,
                         action=action, at=_iso(at), input=data, previous=fingerprint(events),
                         evidence=dict(status=data.get("outcome", "presented"), files=self.policy["hashes"],
                                       release=self.policy["approval"]["auditSha256"], technicalAcceptance=False))
            events.append(event)
            db.execute("UPDATE ds_review SET state=?,checksum=? WHERE pin=?", (encode(events), fingerprint(events), self.pin))
            return dict(event=event, replayed=False)
