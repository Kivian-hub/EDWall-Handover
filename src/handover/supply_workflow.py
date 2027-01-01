"""Local named Supply workflow. Every read replays the immutable decisions in order."""
from base64 import b64encode
from .supply_store import storage
from .supply_access import OPERATIONS, current_link, historical_author, manage
from .supply_personal import ACTIONS, personal
from datetime import date

from .addressed import digest, document
from .auth import _iso
from .epc_response import receipt_or_decision
from .epc_review import timestamp
from .epc_workflow import live, require_access
from .exchange_out import build_e20_handover_set
from .followup import encode
from .intake import exact_text
from .scoped import fingerprint
from .supply import Dossier, portal_row


STEPS = {"returnGaps": "R13", "present": "R13", "remark": "R14", "respond": "R13",
         "accept": "R14", "issue": "R13", "receipt": "R14", "decision": "R14",
         "flag": "R15", "evidence": "R13", "reconcile": "R15", "trial": "R15"}
ORDER = tuple(STEPS)
TABLE = """CREATE TABLE IF NOT EXISTS supply_events(
    scope TEXT NOT NULL, seq INTEGER NOT NULL, action TEXT NOT NULL, request TEXT NOT NULL,
    body BLOB NOT NULL, checksum TEXT NOT NULL, PRIMARY KEY(scope,seq),
    UNIQUE(scope,action), UNIQUE(scope,request))"""


class SupplyReview(Dossier):
    sequence = ORDER
    steps = STEPS

    def __init__(self, path, pin, auth):
        super().__init__(path, pin)
        self.auth = auth
        self.users = {u: r for r, u in self.accounts.items()}
        with storage(auth) as db, db:
            db.execute(TABLE)
            db.execute("CREATE TABLE IF NOT EXISTS supply_project(id INTEGER PRIMARY KEY CHECK(id=1), pin TEXT)")
            db.execute("INSERT OR IGNORE INTO supply_project VALUES(1,?)", (pin,))
            self.bound(db)
            db.execute("CREATE TABLE IF NOT EXISTS supply_head(scope TEXT PRIMARY KEY, total INTEGER, checksum TEXT)")
            db.execute("INSERT OR IGNORE INTO supply_head VALUES(?,?,?)", (self.pin, 0, fingerprint([])))

    def bound(self, db):
        require_access(db.execute("SELECT pin FROM supply_project WHERE id=1").fetchone() == (self.pin,))

    def presented(self, corrected=False):
        packet = dict(subject=self.subject, items=[portal_row(x, "R14") for x in self.items],
                      basis=self.policy["auditSha256"])
        if corrected:
            packet["assetEvidence"] = self.policy["resolution"]
        return packet

    def event(self, actor, data, events, at):
        require_access(len(events) < len(self.sequence))
        action = self.sequence[len(events)]
        require_access(data["action"] == action and self.accounts[self.steps[action]] == actor
                       and data["subject"] == self.subject and exact_text(data["reason"])
                       and len(data["reason"]) <= 500 and exact_text(data["requestId"])
                       and len(data["requestId"]) <= 100)
        if not events:
            require_access(all(timestamp(v["audit"]["at"]) <= timestamp(at) for v in self.items)
                           and all(timestamp(v["at"]) <= timestamp(at) for v in self.policy["flow"]))
        if events:
            previous = next(reversed(events.values()))
            require_access(timestamp(previous["at"]) <= timestamp(at))
        keys = {"action", "subject", "reason", "requestId"}
        resolution = self.policy["resolution"]
        row = self.items[0]
        proof = dict(training=True, operationalAcceptance=False)
        if action in ("present", "issue", "trial"):
            keys.add("members")
            require_access(data["members"] == [x["rowId"] for x in self.items])
        if action == "returnGaps":
            gaps = self.base["periods"][-1]
            proof.update(date=gaps["date"], to="EPC", missing=gaps["missing"], retained=True,
                         sourceEvents=self.policy["flow"], original=self.base["sourceSha256"],
                         received=self.policy["supplySha256"], checked=len(self.items))
        elif action == "present":
            proof.update(recipient=self.accounts["R14"], count=len(self.items),
                         systems=self.systems, auditSha256=self.policy["auditSha256"],
                         supplySha256=self.policy["supplySha256"], blocking=[], issued=False,
                         artifactSha256=fingerprint(self.presented()))
        elif action == "remark":
            keys.update(("rowId", "field", "due"))
            require_access(data["rowId"] == row["rowId"] and data["field"] == "asset"
                           and date.fromisoformat(data["due"]) >= timestamp(at).date())
            proof.update(rowId=row["rowId"], tagId=row["tagId"], field="asset", due=data["due"],
                         condition=data["reason"], to=self.accounts["R13"], status="returned",
                         before=events["present"]["evidence"]["artifactSha256"])
        elif action == "respond":
            proof.update(rowId=row["rowId"], tagId=row["tagId"], asset=row["asset"],
                         responseTo=fingerprint(events["remark"]), recipient=self.accounts["R14"],
                         basisSha256=resolution["sha256"], status="resubmitted", count=48,
                         before=fingerprint(self.presented()), after=fingerprint(self.presented(True)))
        elif action == "accept":
            proof.update(response=fingerprint(events["respond"]), status="accepted",
                         remarksClosed=1, count=48, issued=False, rechecked=fingerprint(self.presented(True)))
        elif action == "issue":
            pin = digest(self.copy)
            release = build_e20_handover_set(
                release_id="HO-" + fingerprint([self.subject, events["accept"], pin])[:24],
                release_revision=self.subject["edition"], baseline_id=self.pin, baseline_revision="02",
                recipient_id=self.accounts["R14"], scope={**self.subject, "fullProject": False},
                items=[{k: item[k] for k in ("rowId", "tagId", "tag", "eq", "serial", "globalId")}
                       for item in self.items], files=[dict(name="copy.zip", sha256=pin)])
            proof.update(archiveSha256=pin, E20=release, acceptanceSha256=fingerprint(events["accept"]))
        elif action in ("receipt", "decision"):
            keys.update(("packageSha256", "archiveSha256", "recipientId"))
            if action == "decision":
                keys.add("outcome")
            proof = receipt_or_decision(actor, action, data, events, at)
        elif action == "routeHub":
            proof.update(recipient="Hub", audience=[self.accounts["R13"], self.accounts["R14"]],
                         status="prepared", files={k:digest(v) for k,v in self.hub_files(events).items()},
                         externalTransmission=False)
        else:
            require_access(events["decision"]["evidence"]["businessDecision"] == "accepted")
            if action == "flag":
                proof.update(rowId=row["rowId"], tagId=row["tagId"], previous=resolution["old"],
                             registry=row["asset"], status="held", to=self.accounts["R13"])
            elif action == "evidence":
                proof.update(answer=resolution, responseTo=fingerprint(events["flag"]))
            elif action == "reconcile":
                proof.update(resolution=resolution, excluded=[], eligible=len(self.items),
                             responseTo=fingerprint(events["evidence"]), automaticMerge=False)
            else:
                proof.update(count=len(self.items), excluded=[], csvSha256=digest(self.eam),
                             mode="offline", imported=0, externalTransmission=False)
        require_access(set(data) == keys)
        return dict(id=self.project+"-HO-"+fingerprint([self.pin, actor, data, at])[:20],
                    actor=actor, role=self.steps[action], action=action, at=at, input=data, evidence=proof,
                    previous=fingerprint(list(events.values())))

    def history(self, db, now):
        events = {}
        self.bound(db)
        query = "SELECT seq,action,request,body,checksum FROM supply_events WHERE scope=? ORDER BY seq"
        for n, action, request, raw, pin in db.execute(query, (self.pin,)):
            require_access(n == len(events)+1 and digest(raw) == pin)
            row = document(raw, "supply-event")
            require_access(action == row["action"] and request == row["input"]["requestId"]
                           and timestamp(row["at"]) <= now and historical_author(db, self, row["actor"], _iso(timestamp(row["at"])))
                           and encode(self.event(row["actor"], row["input"], events, row["at"])) == raw)
            events[action] = row
        head = db.execute("SELECT total,checksum FROM supply_head WHERE scope=?", (self.pin,)).fetchone()
        require_access(head == (len(events), fingerprint(list(events.values()))))
        return events

    def view(self, role, events):
        next_action = self.sequence[len(events)] if len(events) < len(self.sequence) else None
        if "decision" in events and events["decision"]["evidence"]["businessDecision"] != "accepted":
            next_action = None
        result = dict(subject=self.subject, role=role, account=self.accounts[role], training=True,
                      hasAnalytics="trial" in events and "routeHub" in self.sequence,
                      operationalTransfer=False, startAuthorized=False, imported=0,
                      actions=[next_action] if self.steps.get(next_action) == role else [],
                      items=[portal_row(v, role) for v in self.items], systems=self.systems,
                      events=[r for k, r in events.items() if role == "R13"
                              or role == "R14" and k in ORDER[1:8]
                              or role == "R15" and k in ORDER[8:]])
        if role == "R13":
            result.update(periods=self.base["periods"], queries=self.base["queries"],
                          defects=self.base["defects"], registry=self.registry,
                          current=dict(ready=48, confirmed=48, missing=[]))
        if role == "R14":
            result["history"] = self.base["history"]
            if "respond" in events:
                result["assetEvidence"] = self.policy["resolution"]
        if role in ("R13", "R14") and "issue" in events:
            result.update(E20=events["issue"]["evidence"]["E20"],
                          E30=[events[k]["evidence"]["E30"] for k in ("receipt", "decision") if k in events])
        if role == "R15":
            result.update(history=self.base["periods"], previous=self.base["originalEam"],
                          held=[] if "reconcile" in events else [self.project + "-S001"],
                          ready=48 if "reconcile" in events else 47, receipt=events["decision"]["evidence"]["E21"])
        return result

    def hub_files(self, events):
        result = events["decision"]["evidence"]
        require_access(result["businessDecision"] == "accepted" and "trial" in events)
        receipt = events["receipt"]["evidence"]
        return {"E20.json":encode(events["issue"]["evidence"]["E20"]),
                "technical.json":encode(receipt["E21"]), "received.json":encode(receipt["E30"]),
                "E21.json":encode(result["E21"]), "E30.json":encode(result["E30"])}

    def download(self, role, data, events):
        require_access(set(data) == {"action", "subject", "name", "sha256"} and data["subject"] == self.subject)
        name, pin = data["name"], data["sha256"]
        if name in ("presented.json", "resubmitted.json"):
            revised = name == "resubmitted.json"
            require_access(role in ("R13", "R14") and ("respond" if revised else "present") in events)
            raw = encode(self.presented(revised))
        elif name == "copy.zip":
            require_access(role in ("R13", "R14") and "issue" in events)
            raw = self.copy
        elif name == "eam.csv":
            require_access(role == "R15" and "trial" in events)
            raw = self.eam
        elif name in ("register.csv", "registry.zip"):
            require_access(role == "R13" and self.registry is not None)
            raw = self.read(self.path.with_name(name), self.registry["sha256" if name.endswith("zip") else "csvSha256"])
        elif name == "document.pdf":
            raw = self.pdf(pin)
        else:
            raise PermissionError
        require_access(digest(raw) == pin)
        return dict(name=name, sha256=pin, content=b64encode(raw).decode("ascii"))

    def request(self, token, at, data):
        require_access(isinstance(data, dict) and exact_text(data.get("action")))
        actor = self.auth.resolve_session(token, at=at)
        action = data["action"]
        managing = action in OPERATIONS and "routeHub" in self.sequence
        require_access(actor == self.project+"-R17" if managing else actor in self.users)
        with storage(self.auth) as db, db:
            db.execute("BEGIN IMMEDIATE")
            require_access(live(db, actor) and self.auth.resolve_session(token, at=at) == actor)
            self.verify()
            events = self.history(db, at)
            if managing:
                return manage(db, self, actor, data, at)
            role = self.users[actor]
            data, link = current_link(db, self, actor, data)
            if role == "R14":
                require_access("present" in events)
            elif role == "R15":
                require_access("decision" in events and events["decision"]["evidence"]["businessDecision"] == "accepted")
            if action == "view":
                require_access(len(data) == 1)
                result = self.view(role, events)
                if link:
                    result["subject"] = link
                return result
            if action in ACTIONS:
                return personal(self,db,role,data,events,at,active=link or self.subject)
            if action == "analytics":
                from .supply_reports import report
                require_access("routeHub" in self.sequence)
                return report(self,role,events,data)
            if action == "report":
                require_access(data == {"action":action, "subject":self.subject} and "trial" in events)
                state = self.view(role, events)
                return dict(project=self.project, training=True, subject=self.subject, actor=actor,
                            sourceSha256=self.base["sourceSha256"], currentSha256=self.policy["supplySha256"],
                            auditSha256=self.policy["auditSha256"], events=state["events"], items=state["items"],
                            restrictions=dict(fullProject=False, training=True, commissioned=False, imported=0,
                                              draftB=False, audience=actor, reShare=False, actualStart=False))
            if action == "exportHub":
                require_access(role == "R13" and "routeHub" in events
                               and data == {"action":action, "subject":self.subject})
                result = self.hub_files(events)
                result["handoff.json"] = encode(events["routeHub"])
                return {k:b64encode(v).decode() for k,v in result.items()}
            if action == "lookup":
                require_access(set(data) == {"action", "subject", "filter"} and data["subject"] == self.subject)
                query = data["filter"]
                require_access(isinstance(query, dict) and query and
                               set(query) <= {"eq", "rowId", "tagId", "tag", "system", "serial"})
                matches = [portal_row(x, role) for x in self.items if all(x[k] == v for k, v in query.items())]
                require_access(bool(matches))
                return dict(subject=self.subject, items=matches)
            if action == "period":
                require_access(role == "R14" and set(data) == {"action", "subject", "package"}
                               and data["subject"] == self.subject)
                record = [x for x in self.base["history"]["Calendar"] if x["Пакет"] == data["package"]]
                require_access(len(record) == 1)
                return dict(subject=self.subject, period=record[0])
            if action == "download":
                return self.download(role, data, events)
            require_access(self.steps.get(action) == role)
            if action in events:
                saved = events[action]
                require_access(encode(saved["input"]) == encode(data) and saved["actor"] == actor)
                return dict(event=saved, replayed=True)
            require_access(all(row["input"]["requestId"] != data["requestId"] for row in events.values()))
            event = self.event(actor, data, events, _iso(at))
            raw = encode(event)
            db.execute("INSERT INTO supply_events VALUES (?,?,?,?,?,?)",
                       (self.pin, len(events)+1, action, data["requestId"], raw, digest(raw)))
            db.execute("UPDATE supply_head SET total=?,checksum=? WHERE scope=?",
                       (len(events)+1, fingerprint([*events.values(), event]), self.pin))
            return dict(event=event, replayed=False)
