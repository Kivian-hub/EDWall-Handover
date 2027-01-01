"""Named access to a local, operator-pinned intake catalogue. No client-supplied roles."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
import sqlite3
import re

from .intake import exact_text, unique_members

DIMENSIONS = frozenset("project organization contract discipline module package revision status object_type object_id".split())
READS = frozenset("read search suggest count filter card link export attachment history snapshot background cache".split())
# The catalogue defines exact objects. These ceilings cannot be broadened by a grant.
PROFILES = {
    "R01": ("document", "draft"), "R02": ("finding", "review"),
    "R03": ("submission", "review"), "R04": ("model", "review"),
    "R05": ("publication", "review"), "R06": ("property", "review"),
    "R07": ("standard", "approved"), "R08": ("dashboard", "approved"),
    "R09": ("supply", "issued"), "R10": ("passport", "issued"),
    "R11": ("submission", "draft"), "R12": ("installation", "issued"),
    "R13": ("dossier", "review"), "R14": ("submission", "issued"),
    "R15": ("asset", "accepted"), "R16": ("obligation", "approved"),
}
GATES = {"R03": "verify", "R05": "authorize"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS intake_grants(
    id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, status TEXT NOT NULL, epoch INTEGER NOT NULL,
    approved TEXT, applied TEXT);
CREATE TABLE IF NOT EXISTS intake_history(
    seq INTEGER PRIMARY KEY, target TEXT NOT NULL, revision TEXT NOT NULL, actor TEXT NOT NULL,
    action TEXT NOT NULL, previous TEXT NOT NULL, current TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS intake_people(
    username TEXT PRIMARY KEY, person TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS intake_identity(
    username TEXT PRIMARY KEY, project TEXT NOT NULL, role TEXT NOT NULL);
"""


def check(condition):
    if not condition:
        raise ValueError("Invalid intake catalogue.")


def fingerprint(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def text(value):
    return exact_text(value) and value == value.strip() and len(value) <= 256 and value != "*"


def identifier(value):
    return isinstance(value, str) and re.fullmatch("[A-Za-z0-9][A-Za-z0-9._-]{0,95}", value)


def scope(value):
    return isinstance(value, dict) and value.keys() == DIMENSIONS and all(map(identifier, value.values()))


def names(value):
    return isinstance(value, list) and value and all(map(identifier, value)) and len(set(value)) == len(value)


def matches(hint, current, action, fields, epoch):
    """Compare a scope-1 hint against one locally authorized operation."""
    return (isinstance(hint, dict) and hint.keys() == {"version", "scope", "action", "fields", "epoch"}
            and hint["version"] == "scope-1" and scope(current) and hint["scope"] == current
            and identifier(action) and action == hint["action"] and names(hint["fields"])
            and set(hint["fields"]) == set(fields) and type(hint["epoch"]) is int
            and type(epoch) is int and 0 < epoch < 2**53 and epoch == hint["epoch"])


def permitted(role, record):
    area = record["scope"]
    if (area["object_type"], area["status"]) != PROFILES.get(role):
        # Both intake officers must examine the very same submission revision.
        if not (area["object_type"] == "submission" and (
                role == "R05" and area["status"] == "review" or
                role in ("R11", "R14") and area["status"] in ("returned", "accepted"))):
            return False
    if role == "R14":
        return (record.get("presented") is True and identifier(record.get("recipient"))
                and exact_text(record["fields"].get("issued")))
    return True


def _validate_record(record, project):
    check(isinstance(record, dict) and set(record) <= {
        "scope", "fields", "author", "recipient", "presented", "attachment", "history", "historyRecords"})
    check(scope(record.get("scope")) and record["scope"]["project"] == project)
    check(identifier(record.get("author")))
    fields = record.get("fields")
    check(isinstance(fields, dict) and fields and all(identifier(k) and isinstance(v, str) for k, v in fields.items()))
    for key in DIMENSIONS & fields.keys():
        check(fields[key] == record["scope"][key])
    check(fields.get("id", record["scope"]["object_id"]) == record["scope"]["object_id"])
    check(not set(fields) & {"attachment", "history", "historyRecords"})
    if "historyRecords" in record:
        check("history" in record and names(record["historyRecords"]))
    if "history" in record:
        history = record["history"]
        check(isinstance(history, dict) and all(identifier(k) and exact_text(v) for k, v in history.items()))
    for key in ("attachment", "recipient"):
        if key in record:
            check(exact_text(record[key]))
    if "presented" in record:
        check(type(record["presented"]) is bool)


def _validate_grant(grant, roles, records):
    check(isinstance(grant, dict) and set(grant) == {"account", "role", "scope", "fields", "actions", "record"})
    user, role, key = grant["account"], grant["role"], grant["record"]
    check(text(user) and text(role) and roles.get(user) == role and role in PROFILES)
    check(text(key) and key in records and grant["scope"] == records[key]["scope"])
    record = records[key]
    check(permitted(role, record))
    if role == "R14":
        check(user == record["recipient"] and user != record["author"])
    check(names(grant["fields"]) and set(grant["fields"]) <= record["fields"].keys())
    check(names(grant["actions"]))
    check(set(grant["actions"]) <= READS | ({GATES[role]} if role in GATES else set()))
    # Attachments and correspondence are indivisible, separately authorized material.
    if set(grant["actions"]) & {"attachment", "history"}:
        check(set(grant["fields"]) == record["fields"].keys())


def _event(db, key, revision, actor, action, previous, status, reason):
    db.execute("INSERT INTO intake_history VALUES(NULL,?,?,?,?,?,?,?,?)",
               (key, revision, actor, action, previous, status, reason, datetime.now(timezone.utc).isoformat()))


class Catalogue:
    def __init__(self, path, auth):
        data = json.loads(path.read_bytes(), object_pairs_hook=unique_members)
        check(isinstance(data, dict) and set(data) - {"people"} == {"format", "project", "accounts", "records", "grants"})
        check(data["format"] == "handover.intake/1" and text(data["project"]))
        self.auth = auth
        self.project = data["project"]
        self.roles, self.records, self.grants = data["accounts"], data["records"], data["grants"]
        for table in (self.roles, self.records, self.grants):
            check(isinstance(table, dict) and table and all(map(identifier, table)))
        self.people = data.get("people", {u: u for u in self.roles})
        check(isinstance(self.people, dict) and self.people.keys() == self.roles.keys()
              and all(map(identifier, self.people.values())))
        for role in self.roles.values():
            check(text(role) and role in {*PROFILES, "R17"})
        for record in self.records.values():
            _validate_record(record, self.project)
            check(set(record.get("historyRecords", ())) <= self.records.keys())
        check(len({fingerprint(r["scope"]) for r in self.records.values()}) == len(self.records))
        self.pins = {}
        for key, grant in self.grants.items():
            _validate_grant(grant, self.roles, self.records)
            self.pins[key] = fingerprint([grant, self.records[grant["record"]]])
        self._install()

    def _install(self):
        with closing(sqlite3.connect(self.auth.path)) as db, db:
            db.executescript(SCHEMA)
            db.execute("BEGIN IMMEDIATE")
            for user, role in self.roles.items():
                user_row = db.execute("SELECT capabilities FROM auth_users JOIN auth_scoped USING(username) WHERE username=?", (user,)).fetchone()
                check(user_row and not json.loads(user_row[0]))
                db.execute("INSERT OR IGNORE INTO intake_people VALUES(?,?)", (user, self.people[user]))
                check(db.execute("SELECT person FROM intake_people WHERE username=?", (user,)).fetchone()
                      == (self.people[user],))
                db.execute("INSERT OR IGNORE INTO intake_identity VALUES(?,?,?)", (user, self.project, role))
                check(db.execute("SELECT project,role FROM intake_identity WHERE username=?", (user,)).fetchone()
                      == (self.project, role))
            for key, pin in self.pins.items():
                db.execute("INSERT OR IGNORE INTO intake_grants VALUES(?,?,'pending',0,NULL,NULL)", (key, pin))
                check(db.execute("SELECT fingerprint FROM intake_grants WHERE id=?", (key,)).fetchone()[0] == pin)

    @staticmethod
    def _same_person(db, user, other):
        def person(key):
            row = db.execute("SELECT person FROM intake_people WHERE username=?", (key,)).fetchone()
            return row[0] if row else key
        return user == other or person(user) == person(other)

    def _change(self, db, user, key, action, reason, epoch):
        grant = self.grants.get(key)
        if not grant or self._same_person(db, user, grant["account"]) or not text(reason):
            raise PermissionError
        status, version, owner, operator = db.execute(
            "SELECT status,epoch,approved,applied FROM intake_grants WHERE id=?", (key,)).fetchone()
        if type(epoch) is not int or version != epoch:
            raise PermissionError
        role = self.roles[user]
        if action == "approve" and role == "R05" and status in ("pending", "revoked"):
            new, owner, operator = "approved", user, None
        elif action == "apply" and role == "R17" and status == "approved" and not self._same_person(db, user, owner):
            new, operator = "active", user
        elif action == "revoke" and role in ("R05", "R17") and status in ("approved", "active"):
            new = "revoked"
            db.execute("UPDATE auth_sessions SET revoked_at=? WHERE username=? AND revoked_at IS NULL",
                       (datetime.now(timezone.utc).isoformat(), grant["account"]))
        else:
            raise PermissionError
        version += int(action != "approve")
        db.execute("UPDATE intake_grants SET status=?,epoch=?,approved=?,applied=? WHERE id=?",
                   (new, version, owner, operator, key))
        _event(db, "grant/" + key, grant["scope"]["revision"], user, action, status, new, reason)
        return {"status": new, "epoch": version}

    def _allowed(self, db, user, action):
        for key, version in db.execute("SELECT id,epoch FROM intake_grants WHERE status='active' ORDER BY id"):
            grant = self.grants.get(key)
            if grant and grant["account"] == user and action in grant["actions"]:
                record = self.records[grant["record"]]
                if permitted(self.roles[user], record) and grant["scope"] == record["scope"]:
                    yield key, version, grant, record

    def _references(self, db, user, data):
        # These are Hub hints only. Never activate an E16 or import an entitlement from a hint.
        if not isinstance(data, dict) or data.keys() != {"schema", "purpose", "project", "records", "sha256"}:
            raise PermissionError
        if (data["schema"] != "edwall.hub.e26.references/1" or data["purpose"] != "E26"
                or data["project"] != self.project or not isinstance(data["records"], list)
                or not data["records"] or data["sha256"] != fingerprint({k: v for k, v in data.items() if k != "sha256"})):
            raise PermissionError
        keys = {"id", "revision", "sha256", "document", "tag"}
        allowed = set()
        for _, _, grant, record in self._allowed(db, user, "read"):
            if keys <= set(grant["fields"]):
                allowed.add(fingerprint({k: record["fields"][k] for k in keys}))
        requested = {fingerprint(r) for r in data["records"]}
        if len(requested) != len(data["records"]) or not requested <= allowed:
            raise PermissionError
        return {"count": len(requested)}

    def reviewed(self, key, selection):
        """Resolve a pinned selection only while both independent local grants remain current."""
        record = self.records.get(key)
        if (not record or record["fields"].get("attachmentSha256") != fingerprint(selection)
                or selection.get("binding", {}).get("projectCode") != self.project):
            raise PermissionError
        with closing(sqlite3.connect(self.auth.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            events = db.execute("SELECT seq,actor,action,current FROM intake_history WHERE target=? ORDER BY seq",
                                ("record/" + fingerprint(record),)).fetchall()
            if [(a, s) for _, _, a, s in events] != [("verify", "verified"), ("authorize", "authorized")]:
                raise PermissionError
            if (self._same_person(db, events[0][1], events[1][1])
                    or any(self._same_person(db, e[1], record["author"]) for e in events)):
                raise PermissionError
            for seq, user, action, _ in events:
                if user not in self.auth.list_usernames() or GATES.get(self.roles.get(user)) != action:
                    raise PermissionError
                grants = [gid for gid, _, grant, _ in self._allowed(db, user, action)
                          if grant["record"] == key and "attachmentSha256" in grant["fields"]]
                if len(grants) != 1 or db.execute(
                        "SELECT 1 FROM intake_history WHERE target=? AND seq>?",
                        ("grant/" + grants[0], seq)).fetchone():
                    raise PermissionError
            return selection

    def _gate(self, db, user, action, grant, record, reason):
        if self._same_person(db, user, record["author"]) or not text(reason) or GATES.get(self.roles[user]) != action:
            raise PermissionError
        target = "record/" + fingerprint(record)
        last = db.execute("SELECT actor,current,reason FROM intake_history WHERE target=? ORDER BY seq DESC LIMIT 1",
                          (target,)).fetchone()
        previous, new = {"verify": ("pending", "verified"), "authorize": ("verified", "authorized")}[action]
        if last and last == (user, new, reason):
            return {"status": new, "replayed": True}
        if (last[1] if last else "pending") != previous or (last and self._same_person(db, user, last[0])):
            raise PermissionError
        _event(db, target, grant["scope"]["revision"], user, action, previous, new, reason)
        return {"status": new, "replayed": False}

    def request(self, token, at, action, *, key="", epoch=None, query="", reason="", hint=None, references=None):
        # Serialize grant changes and release of a result. No result cache survives revocation.
        with closing(sqlite3.connect(self.auth.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            user = self.auth.resolve_session(token, at=at)
            if not user or user not in self.roles or self.auth.capabilities(user):
                raise PermissionError
            if hint is not None and (action not in ("read", "card") or not key):
                raise PermissionError
            if references is not None:
                if action != "read" or hint is not None:
                    raise PermissionError
                return self._references(db, user, references)
            if action in ("approve", "apply", "revoke"):
                return self._change(db, user, key, action, reason, epoch)
            if action == "diagnose" and self.roles[user] == "R17":
                return {"event": "active"}
            if action not in READS and action not in GATES.values():
                raise PermissionError
            rows = []
            visible = {g["record"] for _, _, g, _ in self._allowed(db, user, "read")}
            authorized = False
            for gid, ver, grant, record in self._allowed(db, user, action):
                if key and (key != gid or type(epoch) is not int or epoch != ver):
                    continue
                if action in GATES.values():
                    if not key:
                        raise PermissionError
                    return self._gate(db, user, action, grant, record, reason)
                fields = {k: record["fields"][k] for k in grant["fields"]}
                if hint is not None and not matches(hint, grant["scope"], action, fields, ver):
                    raise PermissionError
                authorized = True
                if query and not any(query.casefold() in v.casefold() for v in fields.values()):
                    continue
                history_ok = (user in record.get("history", {}) and
                              set(record.get("historyRecords", ())) <= visible)
                result = {"key": gid, "epoch": ver, "fields": fields,
                          "available": [a for a in grant["actions"] if (a != "history" or history_ok)
                                        and (a != "attachment" or a in record)]}
                if action in ("attachment", "history"):
                    if not key or action not in record:
                        raise PermissionError
                    if action == "history":
                        if not history_ok:
                            raise PermissionError
                        result[action] = record["history"][user]
                    else:
                        result[action] = record[action]
                rows.append(result)
            if not authorized:
                raise PermissionError
            return {"count": len(rows)} if action == "count" else {"rows": rows}

