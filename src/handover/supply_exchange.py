"""Read immutable, independently pinned supply, owner and return records."""
from datetime import datetime, timezone
import json

from .addressed import digest, document
from .epc_review import by_key, timestamp
from .epc_workflow import require_access as check
from .supply import Dossier, DOCUMENTS
from .supply_ds import read_table
from .supply_inputs import transfer_rows
from .supply_original import primary


class Files:
    def __init__(self, folder, pin):
        self.root = folder.resolve()
        self.pin = pin
        self.index = folder / "SHA256SUMS.txt"
        lines = Dossier.read(self.index, pin).decode("utf-8-sig").splitlines()
        self.pins = {name: value for value, name in (line.split("  ", 1) for line in lines)}
        check(len(lines) == len(self.pins) > 0)

    def raw(self, name):
        path = (self.root / name).resolve()
        check(path.is_relative_to(self.root))
        return Dossier.read(path, self.pins[name])

    def json(self, name):
        return json.loads(self.raw(name + ".json").decode("utf-8-sig"))


class Exchange:
    def __init__(self, path, pin):
        refs = document(Dossier.read(path, pin), "pins")
        self.root = path.parent.parent
        code = self.code = self.root.name
        check(code == refs["project"] and code in ("NPS", "KOT") and refs["training"] is True)

        def files(area):
            return Files(self.root / area, refs["manifests"][area])

        self.baseline, self.exchange, self.owner, self.prior = map(files, ("baseline", "exchange", "owner", "prior"))
        ct = self.exchange
        self.base = primary(self.baseline.index, self.baseline.pin)
        self.before = self.base["sourceSha256"]
        self.after = ct.pins["supply.json"]
        self.review = ct.json("owner-review")
        check(self.review["source"] == self.owner.pin)
        for name in ("decisions", "resolution", "events", "restrictions"):
            check(self.owner.json(name) == self.review["limits" if name == "restrictions" else name])
        for name, value in ct.json("returns").items():
            check(name in ("refer", "referKey") and value == self.prior.json(name))
        check(set(ct.json("returns")) == {"refer", "referKey"})
        self.report = self.review["limits"]
        check(self.report["source"] == self.before and self.report["checked"] == 48
              and self.report["before"] == self.baseline.pins["11_Roles/Supply/EAM.csv"]
              and self.report["after"] == self.owner.pins["eam-reviewed.csv"]
              and len(self.report["held"]) == 4 and self.report["eligible"] == 44)
        self.transfer = ct.json("Supply/transfer")
        check(self.transfer["resolutionSha256"] == ct.pins["Supply/resolution.json"]
              and self.transfer["asBuiltSha256"] == ct.pins["Supply/as-built.json"]
              and self.transfer["resolution"] == self.review["resolution"] == ct.json("Supply/resolution"))
        self.items, self.eam = transfer_rows(self.base, ct.json("supply"), self.transfer, ct.json("Supply/as-built"),
                                            self.review["resolution"], read_table(ct.raw("Supply/EAM.csv")), self.after)
        self.by_id = by_key(self.items, "rowId")
        self.events = ct.json("events")
        self.by_event = by_key(self.events, "id")
        previous = None
        for event in self.events:
            when = timestamp(event["at"])
            check(event["id"].startswith(code+"-") and event["actor"].startswith(code+"-")
                  and when <= datetime.now(timezone.utc) and (not previous or when >= previous))
            previous = when
        self.last = self.events[-1]
        check(self.last["action"] == "prepare-for-audit" and self.last["actor"] == code+"-R09"
              and self.last["details"] == dict(count=48, sha256=self.after, recipient=code+"-R02", productionApproval=False))
        self.documents = {}
        for item in self.items:
            self.check_row(item)
        self.check_replies()

    def check_row(self, row):
        key = row["rowId"]
        code = self.code
        refs = row["events"]
        steps = {"request": code+"-R09", "vendor": code+"-R10"+("" if row["supplier"] == "V01" else "-V02"),
                 "site": row["inspector"], "engineering": row["engineer"], "asset": code+"-R09",
                 "recheck": code+"-R09", "terms": code+"-R16"}
        check(set(refs) == set(steps) and row["author"] == steps["vendor"]
              and row["approval"]["eventId"] == refs["engineering"] and row["approval"]["actor"] == steps["engineering"]
              and row["id"] == row["objectId"] == row["tagId"] and row["equipment"] == row["eq"]
              and row["project"] == code and row["row"] == key and row["page"] == 1)
        hashes = {}
        for kind in DOCUMENTS:
            name, expected = row[kind], row[kind+"Sha256"]
            check(name == f'Supply/{row["supplier"]}/{key[-4:]}/'+{"passport":"Passport", "operating":"Operating",
                  "asBuilt":"AsBuilt"}[kind]+"_R02.pdf" and self.exchange.pins[name] == expected)
            raw = self.exchange.raw(name)
            check(raw.startswith(b"%PDF-") and expected not in self.documents)
            self.documents[expected] = raw
            hashes[name] = expected
        response = row["passport"].rsplit("/", 1)[0]+"/Response_R02.pdf"
        if response in self.exchange.pins:
            check(self.exchange.raw(response).startswith(b"%PDF-"))
            hashes[response] = self.exchange.pins[response]
        basis = {}
        previous = None
        for step, actor in steps.items():
            event = self.by_event[refs[step]]
            data = event["details"]
            check(event["actor"] == actor and event["action"] == step and data["row"] == key
                  and data["beforeSha256"] == self.before and (previous is None or previous <= timestamp(event["at"])))
            previous = timestamp(event["at"])
            if step == "request":
                check(data["target"] == [steps["vendor"], steps["site"]])
            else:
                check(data["objectId"] == row["tagId"])
                if step in ("vendor", "site"):
                    check(data["replyTo"] == refs["request"] and data["modelSha256"] == self.base["modelSha256"]
                          and data["after"] == {f:v for f,v in hashes.items() if (f == row["asBuilt"]) == (step == "site")})
                else:
                    check(data["basis"] == basis and data["after"] == hashes
                          and data["check"]["serial"] == row["serial"] and data["check"]["globalId"] == row["globalId"])
            if step == "asset":
                check(data["pendingR15"] is (key in self.report["held"]) and data["asset"] == row["asset"])
            if step == "engineering":
                check(data["decision"] == row["approval"]["id"] and data["status"] == "confirmed-training")
            basis[step] = event["id"]

    def check_replies(self):
        code = self.code
        op = self.exchange.json("OP")
        self.forward, = [e for e in self.events if e["action"] == "forward-OP"]
        check(op["project"] == code and op["actor"] == self.forward["actor"] == code+"-R09"
              and op["training"] is True and op["receiver"] == code+"-R15"
              and self.forward["details"] == dict(items=op["items"], recipient=op["receiver"], issueAllowed=False))
        self.replies = by_key(op["items"], "rowId")
        issues = by_key([e["record"] for e in self.exchange.json("issues") if e["record"].get("kind") == "OP"], "row")
        check(self.replies.keys() == issues.keys() and len(issues) == 6 and set(self.report["held"]) <= issues.keys())
        for key, reply in self.replies.items():
            row, issue = self.by_id[key], issues[key]
            links = row["events"]
            ref = issue["id"]
            issued, = [e for e in self.events if e["action"] == "issue" and e["details"]["key"] == ref]
            seen, = [e for e in self.events if e["action"] == "read" and e["details"]["key"] == ref]
            receipt = issued["details"]["receipt"]
            check(issued["actor"] == issue["detectedBy"] == code+"-R09" and seen["actor"] == issue["assignedTo"]
                  and receipt["status"] == "applied" and seen["details"]["manifest"] == receipt["current"]
                  and receipt["recipientId"] == seen["actor"] and receipt["projectId"] == code
                  and receipt["current"]["packageId"] == ref and timestamp(issued["at"]) <= timestamp(seen["at"])
                  <= timestamp(self.by_event[reply["id"]]["at"]) <= timestamp(self.forward["at"]))
            check(reply["caseId"] == ref and reply["project"] == code and reply["training"] is True
                  and reply["row"] == key and reply["id"] == links["vendor"] and reply["decision"] == links["engineering"]
                  and reply["recheck"] == links["recheck"] and reply["actor"] == issue["assignedTo"] == row["author"]
                  and reply["to"] == issue["reviewer"] == op["receiver"] and reply["via"] == op["actor"]
                  and reply["reviewer"] == row["engineer"] and ref in self.by_event[reply["id"]]["details"]["issues"]
                  and reply["file"] == row["operating"] and reply["sha256"] == row["operatingSha256"]
                  and reply["before"] == issue["before"] and len(reply["before"]) == 2 and reply["page"] == 1
                  and all(reply[k] == row[k] for k in ("tag","eq","equipment","serial","asset","period","criticality",
                                                          "owner","maintenance","supplier","revision","objectId"))
                  and all(issue[k] == row[k] for k in ("objectId","tag","equipment","supplier","contract")))
            for old in reply["before"]:
                check(self.baseline.pins[old["path"]] == old["sha256"] != reply["sha256"])
                self.baseline.raw(old["path"])
            for item in issue["returns"]:
                check(item["sha256"] == self.prior.pins["refer.json"] and item["rowId"] == key
                      and item["id"] == self.prior.json("refer")["id"] and item["source"] == self.before)
