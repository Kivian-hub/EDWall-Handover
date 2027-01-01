"""Restartable, scope-bound local actions for already assigned users."""
from .supply_store import storage
import json

from .addressed import digest
from .auth import _iso
from .epc_review import timestamp
from .epc_workflow import live, require_access
from .followup import encode
from .intake import exact_text
from .scoped import fingerprint


class NamedActions:
    def __init__(self, path, pin, auth):
        self.path, self.pin, self.auth = path, pin, auth
        self.project = path.parent.parent.name
        require_access(self.project in ("NPS", "KOT"))
        self.accounts = {self.project+"-"+role: role for role in self.steps.values()}
        self.subject = dict(project=self.project, training=True, scopeSha256=pin, profile=self.profile)
        self.load()
        with storage(auth) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS named_actions(pin TEXT PRIMARY KEY, body BLOB, checksum TEXT)")
            db.execute("INSERT OR IGNORE INTO named_actions VALUES(?,?,?)", (pin, encode([]), fingerprint([])))
            require_access(db.execute("SELECT pin FROM named_actions").fetchall() == [(pin,)])

    def derive(self, data, log, at):
        n = len(log)
        require_access(n < len(self.steps))
        action = list(self.steps)[n]
        actor = self.project+"-"+self.steps[action]
        require_access(data["action"] == action and data["subject"] == self.subject and exact_text(data["reason"])
                       and exact_text(data["requestId"]) and set(data) == {"subject", "requestId", "action", "reason"}
                       and all(e["request"]["requestId"] != data["requestId"] for e in log))
        if log:
            require_access(timestamp(log[-1]["at"]) <= timestamp(at))
        proof = self.result(action, log, at)
        return dict(action=action, id=self.project+"-"+action+"-"+fingerprint([data, at])[:15], at=at, actor=actor,
                    previous=fingerprint(log), request=data, proof=proof, training=True, productionApproval=False)

    def request(self, token, at, data):
        actor = self.auth.resolve_session(token, at=at)
        require_access(actor in self.accounts)
        role = self.accounts[actor]
        with storage(self.auth) as db, db:
            db.execute("BEGIN IMMEDIATE")
            require_access(live(db, actor) and self.auth.resolve_session(token, at=at) == actor)
            self.load()
            body, pin = db.execute("SELECT body,checksum FROM named_actions WHERE pin=?", (self.pin,)).fetchone()
            require_access(digest(body) == pin)
            log = json.loads(body)
            for n, event in enumerate(log):
                require_access(live(db, event["actor"]) and timestamp(event["at"]) <= at
                               and event == self.derive(event["request"], log[:n], event["at"]))
            if data == {"action": "view"}:
                return dict(phase=self.profile, account=actor, subject=self.subject,
                            actions=[a for j,(a,r) in enumerate(self.steps.items()) if r == role and j == len(log)],
                            **self.view(role, log))
            require_access(data["subject"] == self.subject)
            action = data["action"]
            if action not in self.steps:
                return self.read(role, data, log)
            require_access(self.steps[action] == role)
            for e in log:
                if e["action"] == action:
                    require_access(e["request"] == data)
                    return dict(event=e, replayed=True)
            event = self.derive(data, log, _iso(at))
            log.append(event)
            db.execute("UPDATE named_actions SET body=?,checksum=? WHERE pin=?", (encode(log), fingerprint(log), self.pin))
            return dict(event=event, replayed=False)
