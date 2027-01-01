"""Transactional local review. Only named, scoped accounts can record a training decision."""
from contextlib import closing
from pathlib import Path
import json
import sqlite3
from base64 import b64encode
from .epc_export import contents, match_selection, verify_copy
from .epc_response import handover, receipt_or_decision

from .addressed import digest, document, is_digest
from .auth import _iso
from .epc_assets import review_trial
from .epc_review import by_key, check_asset, commissioning, evaluate_grounds, read_passport, timestamp
from .intake import exact_text, require
from .scoped import fingerprint

# Request roles are looked up locally. The caller cannot choose a role or recipient.
STEPS = {
    "reply": ("R19", ()), "repeat": ("R22", ("reply",)), "witness": ("R24", ("repeat",)),
    "assemble": ("R13", ("witness",)), "verify": ("R03", ("assemble",)),
    "authorize": ("R05", ("verify",)), "register": ("R23", ("authorize",)),
    "accept": ("R14", ("register",)),
    "issue": ("R13", ("accept",)),
    "receipt": ("R14", ("issue",)), "decision": ("R14", ("receipt",)),
    "trial": ("R13", ()), "rejectKey": ("R15", ("trial",)),
    "proposeKey": ("R03", ("rejectKey",)), "approveKey": ("R05", ("proposeKey",)),
    "retryKey": ("R15", ("approveKey",)),
}
ASSET = {"trial", "rejectKey", "proposeKey", "approveKey", "retryKey"}
TABLE = """CREATE TABLE IF NOT EXISTS epc_events(
    scope TEXT NOT NULL, seq INTEGER NOT NULL, action TEXT NOT NULL, request TEXT NOT NULL,
    fingerprint TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(scope,seq),
    UNIQUE(scope,action), UNIQUE(scope,request))"""


def live(db, user):
    return db.execute("""SELECT 1 FROM auth_users u JOIN auth_scoped s ON u.username=s.username
                         WHERE u.username=? AND u.active=1 AND u.capabilities='[]'""", (user,)).fetchone()


def require_access(condition, message=""):
    if not condition:
        raise PermissionError(message)


class Review:
    def __init__(self, path, pin, auth):
        self.path, self.pin, self.auth = Path(path), pin, auth
        self.policy = document(self.checked(self.path, pin), "review")
        policy = self.policy
        self.anchor = policy["anchor"]
        self.project = self.anchor["projectCode"]
        require(policy["schema"] == "handover.epc.rehearsal/1" and policy["training"] is True
                and self.project in ("NPS", "KOT") and self.anchor["edition"] == "03"
                and self.anchor["ds"] == self.project + "-DS-202611-02-A"
                and self.anchor["objectId"].startswith(self.project + "-"), "SCOPE_MISMATCH", "review")
        self.accounts = policy["accounts"]
        self.roles = {k: v["role"] for k, v in self.accounts.items()}
        require(self.roles.get(policy["recipient"]) == "R14"
                and set(self.roles.values()) == {r for r, _ in STEPS.values()}
                and all(exact_text(v["person"]) for v in self.accounts.values()), "INVALID_ASSIGNMENT", "role")
        require(len(set(v["person"] for v in self.accounts.values())) == len(self.accounts),
                "SELF_APPROVAL", "person")
        self.passport = read_passport(self.checked(self.path.with_name("passport.json"),
                                                   self.anchor["passportSha256"]), self.anchor)
        self.grounds = self.checked(self.path.with_name("grounds.json"), policy["groundsSha256"])
        self.system = self.passport["origin"]["snapshot"]["module"]
        self.pnr = commissioning(policy["commissioning"], self.anchor["tag"], policy["commissioning"][0]["system"])
        self.eam = check_asset(policy["assets"], self.project, self.anchor["objectId"])
        self.trial = review_trial(self.project, self.eam, policy["trial"])
        submission = policy["submission"]
        require(submission["training"] is True and submission["grantsAccess"] is False
                and submission["status"] == "submitted_for_review" and submission["ds"] == self.anchor["ds"]
                and submission["issue"] == self.project + "-H001" and len(submission["rows"]) == 1
                and submission["rows"][0]["objectId"] == self.anchor["objectId"]
                and submission["rows"][0]["supplier"] == "V01", "WRONG_TARGET", "V01")
        row = submission["rows"][0]
        require(submission["schema"] == "EW08-V01-recheck-1" and submission["project"] == self.project
                and submission["scope"] == "one_position_only" and submission["edition"] == self.anchor["edition"]
                and submission["declarant"] == self.project + "-R10" and row["delivery"] == self.project + "-S001"
                and row["tag"] == self.anchor["tag"] and row["equipmentClass"] == self.passport["position"]["classId"],
                "WRONG_TARGET", "V01")
        self.documents = {row["sha256"], *(v["sha256"] for v in self.passport["values"])}
        require(all(is_digest(pin) for pin in self.documents), "INVALID_RECORD", "documents")
        require(self.pnr["system"].endswith("/" + self.system) and
                {x["Вопрос"] for x in policy["history"]} == {self.project + "-H001"} and
                all(x["ID"] == self.anchor["objectId"] and x["Статус"] == "Открыто" for x in policy["history"])
                and set(by_key(policy["relations"], "id")) == set(self.anchor["relations"]),
                "INCOMPLETE_SET", "scope")
        self.subject = dict(project=self.project, edition=self.anchor["edition"], objectId=self.anchor["objectId"],
                            scopeSha256=pin)
        with closing(sqlite3.connect(auth.path)) as db, db:
            db.execute(TABLE)
            db.execute("CREATE TABLE IF NOT EXISTS epc_copies(scope TEXT PRIMARY KEY, payload BLOB NOT NULL)")

    @staticmethod
    def checked(path, pin):
        raw = path.read_bytes()
        require(digest(raw) == pin, "DIGEST_MISMATCH", path.name)
        return raw

    def inspect(self, at):
        self.checked(self.path, self.pin)
        self.checked(self.path.with_name("passport.json"), self.anchor["passportSha256"])
        self.checked(self.path.with_name("grounds.json"), self.policy["groundsSha256"])
        for checksum in self.documents:
            self.checked(self.path.with_name(checksum + ".pdf"), checksum)
        return evaluate_grounds(self.anchor, self.grounds, self.passport, at)

    def history(self, db):
        events = {}
        query = "SELECT seq,action,request,fingerprint,body FROM epc_events WHERE scope=? ORDER BY seq"
        last = None
        for seq, action, request, mark, body in db.execute(query, (self.pin,)):
            row = document(body.encode(), "history")
            current = timestamp(row["at"])
            require(seq == len(events)+1 and (last is None or current >= last), "HISTORY_MISMATCH", "sequence")
            last = current
            require(action in STEPS and STEPS[action][0] == row["role"]
                    and all(dep in events for dep in STEPS[action][1])
                    and row["previous"] == fingerprint(list(events.values())) and row["subject"] == self.subject
                    and action == row["action"] and row["role"] == self.roles[row["actor"]],
                    "HISTORY_MISMATCH", action)
            self.check_event(row, events, request, mark)
            events[action] = row
        return events

    def check_event(self, row, events, request, mark):
        # The last row has no successor. Rebuild the request and response even for that row.
        action, proof = row["action"], row["evidence"]
        data = dict(action=action, requestId=request, subject=self.subject, reason=row["reason"])
        if action in ("receipt", "decision"):
            issue = events["issue"]["evidence"]
            data.update(archiveSha256=issue["archiveSha256"], packageSha256=issue["E20"]["packageSha256"],
                        recipientId=self.policy["recipient"])
            if action == "decision":
                data["outcome"] = proof["businessDecision"]
            expected = receipt_or_decision(row["actor"], action, data, events, row["at"])
        else:
            expected = self.evidence(action, events)
            if action == "issue":
                data["selection"] = proof["selection"]
                manifest = dict(scope=self.subject, recipient=self.policy["recipient"],
                                position=match_selection(self.policy, data["selection"]))
                expected.update(issued=True, selection=data["selection"], archiveSha256=proof["archiveSha256"],
                                E20=handover(manifest, proof["archiveSha256"]), fullProject=False,
                                acceptanceSha256=fingerprint(events["accept"]))
        require(mark == fingerprint([row["actor"], data]) and fingerprint(expected) == fingerprint(proof),
                "HISTORY_MISMATCH", action)

    def permissions(self, db, user, events, status):
        role = self.roles[user]
        if role == "R14":
            require_access(user == self.policy["recipient"] and "register" in events)
        if role == "R23":
            require_access("authorize" in events)
        if role == "R15":
            require_access("trial" in events)
        def current(action):
            return action in events and live(db, events[action]["actor"]) and all(
                current(dep) for dep in STEPS[action][1])
        if role in ("R14", "R23", "R15"):
            require_access(current({"R14": "register", "R23": "authorize", "R15": "trial"}[role]))
        return [name for name, (who, deps) in STEPS.items() if who == role and
                (name in ASSET or status["ready"]) and all(current(dep) for dep in deps)]

    def view(self, user, events, status, permitted):
        role = self.roles[user]
        view = dict(subject=self.subject, role=role, training=True, startAuthorized=False,
                    operationalTransfer=False, actions=[a for a in permitted if a not in events])
        if role in ("R13", "R14"):
            view["selection"] = match_selection(self.policy, {"objectId": self.anchor["objectId"]})
            if "issue" in events:
                view["copy"] = events["issue"]["evidence"]
        if role in ("R22", "R24", "R19", "R13"):
            view["commissioning"] = (self.pnr if role != "R19" else
                                     {"defect": self.pnr["defect"], "reply": self.pnr["evidence"][2]})
        if role in ("R03", "R05", "R13", "R15"):
            view["asset"] = dict(self.eam, trialChecked="retryKey" in events, keyHeld=True,
                                 ownerDecision=None, trial=self.trial if "trial" in events else None)
        if role in ("R03", "R05", "R13"):
            view.update(check=status, history=self.policy["history"], relations=self.policy["relations"],
                        grounds=document(self.grounds, "report"), passport=self.passport,
                        supplierRecord=self.policy["submission"])
        if role in ("R14", "R23"):
            view["inventory"] = self.inventory()
            if role == "R14":
                view["passport"] = self.passport
                view["relations"] = self.policy["relations"]
        view["events"] = [v for k, v in events.items() if
                          (role in ("R03", "R05", "R13") or v["actor"] == user or
                           (role == "R15" and k in ASSET))]
        if role in ("R03", "R05", "R13", "R14"):
            view["status"] = [events[k]["evidence"]["E30"] for k in ("receipt", "decision") if k in events]
            if "decision" in events:
                view["decision"] = events["decision"]["evidence"]["E21"]
        return view

    def inventory(self):
        return dict(ds=self.anchor["ds"], tag=self.anchor["tag"], recipient=self.policy["recipient"],
                    system=self.pnr["system"], objectId=self.anchor["objectId"],
                    passportSha256=self.anchor["passportSha256"], relations=self.anchor["relations"],
                    fields=[x["slot"] for x in self.passport["values"]],
                    model=self.passport["model"], completeForSelectionOnly=True, fullProject=False)

    def evidence(self, action, events):
        if action == "trial":
            return dict(eligibleSha256=self.trial["csvSha256"], count=len(self.eam["eligible"]),
                        excluded=self.eam["conflict"])
        if action in ASSET:
            conflict = self.eam["conflict"]
            return dict(row=conflict["row"], original=conflict["source"], rejected=conflict["target"],
                        disposition="hold", ownerDecision=None, checkedResponseSha256=fingerprint(self.trial["response"]),
                        trialOnly=True, externalImport=False)
        if action in ("reply", "repeat", "witness"):
            return dict(system=self.pnr["system"], defect=self.pnr["defect"], technicalAcceptance=False,
                        startAuthorized=False, evidenceSha256=fingerprint(self.pnr["evidence"]))
        return dict(inventorySha256=fingerprint(self.inventory()), recipient=self.policy["recipient"],
                    groundsSha256=self.policy["groundsSha256"], issued=False)

    def copy_bytes(self, db, events):
        row = db.execute("SELECT payload FROM epc_copies WHERE scope=?", (self.pin,)).fetchone()
        require_access(row is not None)
        proof = events["issue"]["evidence"]
        manifest = verify_copy(row[0], proof["archiveSha256"], self.project, self.policy["recipient"])
        require_access(proof["E20"] == handover(manifest, proof["archiveSha256"])
                       and manifest["scope"] == self.subject
                       and manifest["acceptanceSha256"] == fingerprint(events["accept"]))
        return row[0]

    def request(self, token, at, data):
        require_access(isinstance(data, dict) and exact_text(data.get("action")))
        action = data["action"]
        user = self.auth.resolve_session(token, at=at)
        require_access(user in self.roles)
        with closing(sqlite3.connect(self.auth.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            require_access(live(db, user) and self.auth.resolve_session(token, at=at) == user)
            status = self.inspect(at)
            events = self.history(db)
            permitted = self.permissions(db, user, events, status)
            if action in ("download", "view", "issue", "receipt", "decision") and self.roles[user] in ("R13", "R14") and "issue" in events:
                require_access(status["ready"] and all(live(db, events[k]["actor"]) for k in
                                ("reply", "repeat", "witness", "assemble", "verify", "authorize", "register", "accept", "issue")))
            if action == "view" and "issue" in events and self.roles[user] in ("R03", "R05", "R13", "R14"):
                self.copy_bytes(db, events)
            if action == "download":
                require_access(set(data) == {"action", "subject", "archiveSha256"} and data["subject"] == self.subject
                               and self.roles[user] in ("R13", "R14") and "issue" in events
                               and data["archiveSha256"] == events["issue"]["evidence"]["archiveSha256"])
                blob = self.copy_bytes(db, events)
                return dict(archiveSha256=digest(blob), file=b64encode(blob).decode())
            if action == "view" and len(data) == 1:
                return self.view(user, events, status, permitted)
            keys = {"action", "subject", "reason", "requestId"}
            if action == "issue":
                keys.add("selection")
            if action in ("receipt", "decision"):
                keys.update(("archiveSha256", "packageSha256", "recipientId"))
            if action == "decision":
                keys.add("outcome")
            require_access(action in permitted and set(data) == keys
                           and data["subject"] == self.subject and exact_text(data["reason"])
                           and len(data["reason"]) <= 350 and exact_text(data["requestId"])
                           and len(data["requestId"]) <= 128)
            if action in ("receipt", "decision", "issue") and "issue" in events:
                self.copy_bytes(db, events)
            mark = fingerprint([user, data])
            prior = db.execute("SELECT fingerprint,body FROM epc_events WHERE scope=? AND (request=? OR action=?)",
                               (self.pin, data["requestId"], action)).fetchall()
            if prior:
                require_access(len(prior) == 1 and prior[0][0] == mark)
                return dict(event=json.loads(prior[0][1]), replayed=True)
            evidence = self.evidence(action, events)
            if action in ("receipt", "decision"):
                evidence = receipt_or_decision(user, action, data, events, _iso(at))
            if action == "issue":
                payload = contents(self, events, data["selection"])
                manifest = verify_copy(payload, digest(payload), self.project, self.policy["recipient"])
                db.execute("INSERT INTO epc_copies VALUES (?,?)", (self.pin, payload))
                evidence.update(issued=True, archiveSha256=digest(payload), selection=data["selection"],
                                E20=handover(manifest, digest(payload)),
                                acceptanceSha256=manifest["acceptanceSha256"], fullProject=False)
            event = dict(actor=user, role=self.roles[user], action=action, at=_iso(at),
                         subject=self.subject, reason=data["reason"], evidence=evidence,
                         previous=fingerprint(list(events.values())))
            if events:
                require_access(timestamp(event["at"]) >= timestamp(next(reversed(events.values()))["at"]))
            db.execute("INSERT INTO epc_events VALUES (?,?,?,?,?,?)",
                       (self.pin, len(events)+1, action, data["requestId"], mark, json.dumps(event, ensure_ascii=False)))
            return dict(event=event, replayed=False)
