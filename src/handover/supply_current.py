"""Verify independent Audit deliveries of the complete registers and limited DS A and B."""
from collections import Counter
from datetime import datetime, timezone

from .addressed import document, is_digest, digest
from .epc_export import archive
from .epc_review import by_key, timestamp
from .epc_workflow import require_access as check
from .supply import Dossier
from .supply_ds import TABLES, check_tables, read_table
from .supply_exchange import Files
from .supply_registry import register_rows


def gate(folder, code, party, ref, revision):
    data = folder.json("decisions")
    release = folder.json("R05")
    package = code+"-Registry-"+revision if party=="Registry" else code+"-DS-202612-"+revision+"-"+party
    check(data["accepted"] is True and data["actor"]==code+"-R05" and data["training"] is True
          and data["customerDecision"] is None and data["project"]==code and data["revision"]==revision
          and data["package"]==package and data["asOf"]=="2026-12-31" and data["issues"]==[]
          and data["history"][-1]==release and data["at"]==release["at"])
    steps = [("reconcile","R03","prepared"),("review","R02","verified"),
             ("approve","R05","approved"),("release","R05","issued")]
    if party!="Registry":
        steps = [("submit","R11","submitted"),("technical","R06","substantiated"),*steps]
    check(len(steps)==len(data["history"]))
    parent, seen, then = ref, {ref}, None
    for ev,(action,role,status) in zip(data["history"],steps):
        at = timestamp(ev["at"])
        check(ev["parent"]==parent and ev["id"] not in seen and ev["ref"]==ref and ev["action"]==action
              and ev["actor"]==code+"-"+role+("-"+party if role=="R11" else "") and ev["role"]==role
              and ev["status"]==ev["decision"]==status and ev["project"]==code and ev["package"]==package
              and ev["target"]==party and ev["hashes"]==data["inputs"] and at<=datetime.now(timezone.utc)
              and (then is None or then<=at))
        parent, then = ev["id"], at
        seen.add(parent)
    return data


def review_log(code, review, ref, pins):
    check(review and len(review)%2==0)
    events = set()
    issues = {}
    pending = {}
    targets = set()
    for second in review:
        if second["action"]=="answer":
            check(second["id"] not in pending and second["target"] not in targets)
            pending[second["id"]]=second
            targets.add(second["target"])
            continue
        check(second["action"]=="recheck" and second.get("parent") in pending)
        first = pending.pop(second["parent"])
        check(first["role"] in ("R01","R10","R11","R12") and second["role"] in ("R02","R03","R04")
              and first["action"]=="answer" and second["action"]=="recheck"
              and first["status"]=="answered" and second["status"]=="verified"
              and first["id"]==second["parent"] and first["target"]==second["target"]
              and first["items"]==second["items"] and first["evidence"]==second["evidence"]
              and timestamp(first["at"])<=timestamp(second["at"]))
        for event in (first,second):
            check(event["id"] not in events and event["ref"]==ref and event["project"]==code
                  and event["actor"].split("-")[:2]==[code,event["role"]]
                  and is_digest(event["evidence"]) and event["count"]==len(event["items"])>0)
            events.add(event["id"])
        for it in second["items"]:
            check(it["id"] not in issues and it["id"].startswith(code+"-") and is_digest(it["before"])
                  and it["before"]!=it["sha256"]==pins[it["source"]])
            issues[it["id"]] = dict(it, answer=first["id"], recheck=second["id"], author=first["actor"],
                                    reviewer=second["actor"])
    check(not pending)
    return issues


class Current:
    def __init__(self,path,pin):
        plan = document(Dossier.read(path,pin),"monthly")
        self.code = code = path.parent.parent.name
        check(plan["project"]==code and code in ("NPS","KOT") and plan["training"] is True
              and set(plan["folders"])=={"A","B","registry"})
        self.required = {path:pin}
        self.scopes = {}
        for name,h in plan["folders"].items():
            files = self.scopes[name] = Files(path.parent/name,h)
            self.required[files.index] = h
            allowed = ({"Tags.csv","Equipment.csv","Links.csv","Documents.csv","proof.json","manifest.json",
                        "review.json","History/Snapshots.csv","History/IssueState.csv"} if name=="registry" else
                       {f+".csv" for f in TABLES})
            if name=="registry" and ("receipts" in plan or "History/evidence.json" in files.pins):
                allowed.add("History/evidence.json")
            check(set(files.pins)==allowed|{"R05.json","decisions.json"})
            for item,sha in files.pins.items():
                self.required[files.root/item] = sha
        registry = self.scopes["registry"]
        m = registry.json("manifest")
        self.inputs = m["inputs"]
        self.counts = m["counts"]
        self.ref = registry.json("R05")["ref"]
        self.revision = registry.json("decisions")["revision"]
        check(self.revision.isdecimal() and len(self.revision)==2 and int(self.revision)>=4)
        self.gate = gate(registry,code,"Registry",self.ref,self.revision)
        check(m["projectCode"]==code and m["schema"]=="edwall.audit.accepted-registry/1" and m["complete"] is True
              and m["training"] is True and not m["excluded"] and m["files"]==self.gate["inputs"]
              and set(m["files"])=={"03_Input/CSV/"+n+".csv" for n in ("Tags","Equipment","Links","Documents")}
              and all(is_digest(v) for v in self.inputs.values()))
        originals = {}
        tables = {}
        check(set(self.counts)=={k for k in registry.pins if k.endswith(".csv")})
        for name,count in self.counts.items():
            key = name if name.startswith("History/") else "03_Input/CSV/"+name
            check(registry.pins[name]==self.inputs[key] and (key.startswith("History/") or m["files"][key]==self.inputs[key]))
            originals[name] = registry.raw(name)
            tables[name] = read_table(originals[name])
            check(len(tables[name])==count)
        self.tags = by_key(tables["Tags.csv"],"ID")
        self.units = by_key(tables["Equipment.csv"],"ID")
        self.csv = register_rows(code,tables["Tags.csv"],tables["Equipment.csv"])
        self.zip = archive({name:originals[name] for name in ("Tags.csv","Equipment.csv")})
        links = tables["Links.csv"]
        by_key(links,"ID связи")
        names = {t["Тег"] for t in self.tags.values()} | {e["Изделие"] for e in self.units.values()}
        check(all(r["Проект"]==code and r["Откуда"] in names and r["Куда"] in names for r in links))
        check(Counter((r["Откуда"],r["Куда"]) for r in links if r["Вид связи"]=="Установлено")
              ==Counter((e["Тег"],e["Изделие"]) for e in self.units.values()))
        states = by_key(tables["History/IssueState.csv"],"Вопрос")
        check(states[code+"-H001"]["ID"]==code+"-T000001"
              and all(r["Статус"]=="Закрыто" and r["Срез"]=="2026-12-31" for r in states.values()))
        self.documents = by_key(tables["Documents.csv"],"Номер")
        docs = by_key(tables["Documents.csv"],"Файл")
        proof = registry.json("proof")
        check(proof.keys()==self.tags.keys())
        history="History/evidence.json"
        if history in registry.pins:
            check(self.inputs[history]==registry.pins[history])
            evidence=registry.json("History/evidence")
            check(evidence and set(evidence)<=states.keys())
            for key,entry in evidence.items():
                uid=states[key]["ID"]
                unit=self.units[uid]
                check(entry["identity"]==[uid,unit["Изделие"],unit["A3"],unit["A7"]]
                      and entry["basis"]==proof[uid] and entry["reason"]==states[key]["Нарушение"])
        for key,evidence in proof.items():
            check(("Equipment" in evidence)==(key in self.units) and {"Tags","AsBuilt"}<=evidence.keys())
            for kind,location in evidence.items():
                if kind=="scan":
                    continue
                name,page = location
                check(name in self.inputs and 0<int(page)<=int(docs[name]["Листов"]))
        review = registry.json("review")
        self.issues = review_log(code,review,self.ref,self.inputs)
        check(max(timestamp(x["at"]) for x in review)<=timestamp(self.gate["at"]))
        fixes = [i for i in self.issues.values() if i["source"].endswith("7012.pdf") and i["receipt"]]
        if code=="NPS" and self.revision=="05":
            check(fixes and all(docs[t["source"]]["Редакция"]=="05" for t in fixes))
        self.review_ids = [x["id"] for x in review]
        self.model = path.parent/"V3.ifc"
        self.required[self.model] = self.inputs["07_3D/"+code+".ifc"]
        check(self.required[self.model]==plan["ifc"])
        lines = Dossier.read(self.model,plan["ifc"]).decode("utf8").splitlines()
        self.by_guid = {}
        for line in lines:
            parts = line.split("'")
            if len(parts)>4 and len(parts[1])==22:
                check(parts[1] not in self.by_guid)
                self.by_guid[parts[1]]=parts[3]
        self.parties = {party:self.party(party) for party in ("A","B")}
        check(not set(self.parties["A"]["ids"]) & set(self.parties["B"]["ids"]))
        self.summary = dict(counts=self.counts,release=self.gate["history"][-1]["id"],revision=self.revision,
                            source=registry.pin,reference=self.ref,reviewed=len(self.issues),batches=len(review)//2,
                            resolved7012=len(fixes),reviewSha256=registry.pins["review.json"],modelSha256=plan["ifc"],
                            zipSha256=digest(self.zip),csvSha256=digest(self.csv),passportsIssued=0,
                            scope="Tags/Equipment",productionApproval=False)
        if "receipts" in plan:
            from .sheet_intake import verify_references
            check(set(plan["receipts"])=={"sheets","audit"})
            proof={}
            for name,h in plan["receipts"].items():
                filename=path.parent/(name+".json")
                self.required[filename]=h
                proof[name]=Dossier.read(filename,h)
            self.summary["references"]=verify_references(self,proof["sheets"],proof["audit"])

    def verify(self):
        for path,h in self.required.items():
            Dossier.read(path,h)

    def party(self,part):
        folder = self.scopes[part]
        data = gate(folder,self.code,part,self.ref,self.revision)
        raw = {k:folder.raw(k+".csv") for k in TABLES}
        hashes = {k+".csv":digest(v) for k,v in raw.items()}
        check(data["inputs"]==hashes==data["checks"]["hashes"] and data["checks"]["package"]==data["package"]
              and all(v==self.inputs["DS/"+part+"/"+k] for k,v in hashes.items()))
        pages = {key+"@"+rev:int(doc["Листов"]) for key,doc in self.documents.items()
                 for rev in ("00","01","02","03",doc["Редакция"])}
        tables = check_tables(self.code,part,raw,data["checks"]["counts"],pages,self.revision)
        for kind,prop,index in (("Tags","TagProps",self.tags),("Equipment","EqProps",self.units)):
            for t in tables[kind]:
                check(all(t[k]==index[t["ID"]][k] for k in ("Тег","Класс","Модуль")))
                if kind=="Tags":
                    check(self.by_guid[t["GlobalId"]]==t["Тег"])
                else:
                    check(t["Изделие"]==index[t["ID"]]["Изделие"])
            for t in tables[prop]:
                check(index[t["ID"]][t["Поле"]]==t["Значение"])
        changes = []
        for key,it in self.issues.items():
            if not it["source"].startswith("DS/"+part+"/"):
                continue
            kind = it["source"].split("/")[2][:-4]
            check(kind in ("TagProps","EqProps") and it["author"]==self.code+"-R11-"+part and it["reviewer"]==self.code+"-R03")
            updated, = [x for x in tables[kind] if x["ID"]==it["object"] and x["Поле"]==it["field"]]
            check(updated["Значение"]==it["value"] and it["sha256"]==hashes[kind+".csv"])
            changes.append(dict(it,document=updated["Номер"],page=updated["Лист"],table=kind))
        check(len(changes)==(3 if part=="B" else 0))
        technical = data["checks"]["technical"]
        check(data["history"][1]["technical"]==technical and {t["decision"]["ID"] for t in technical}
              =={self.code+"-TD"+suffix for suffix in (("01",) if part=="A" else ("02","03"))})
        for t in technical:
            updated = t["after"]
            key = updated["ID"]
            decision = t["decision"]
            serial = decision["ID"]==self.code+"-TD03"
            if serial:
                check(updated in tables["EqProps"] and updated["Поле"]=="A3" and updated["ID поля"]=="CFIHOS-10000163"
                      and updated["Значение"]==decision["Вариант 2"]==self.units[key]["A3"]
                      and t["before"]==decision["Вариант 1"] and t["before"]!=updated["Значение"])
            else:
                check(updated in tables["TagProps"] and updated["Значение"]==decision["Принятое значение"]
                      and t["before"]==(updated["Значение"] if part=="A" else decision["Вариант 1"]))
            check(updated in tables["TagProps"]+tables["EqProps"] and decision["Владелец"]=="R06"
                  and decision["ID"]==updated["Решение"] and decision["Поле"]==("A3 изделия" if serial else updated["Поле"])
                  and decision["Подрядчик"]==part and self.by_guid[t["model"]]==self.tags[key]["Тег"]
                  and t["order"]==self.units[key]["A7"]
                  and t["documentSha256"]==self.inputs[self.documents[updated["Номер"]]["Файл"]])
        blob = archive({k+".csv":v for k,v in raw.items()})
        return dict(package=data["package"],approval=data["history"][-1],history=data["history"],changes=changes,
                    counts=data["checks"]["counts"],hashes=hashes,ids=[t["ID"] for t in tables["Tags"]],
                    archiveSha256=digest(blob),blob=blob,properties=320,scopeSha256=folder.pin)
