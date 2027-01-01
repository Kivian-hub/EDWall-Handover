"""Open a formal correction request against the pre-existing intake, without editing it."""
from .supply_store import storage

from .addressed import digest, document
from .auth import _iso
from .epc_workflow import live, require_access
from .followup import encode
from .intake import exact_text
from .scoped import fingerprint
from .supply_original import primary
from .supply import Dossier
from base64 import b64encode
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


def export_requests(project, events):
    require_access(list(events)==["inspect","refer","inspectKey","referKey"])
    files={key+".json":encode(value) for key,value in events.items()}
    return archive_with_inventory(project+"-requests.zip", files)


def archive_with_inventory(name, items):
    files = dict(items)
    require_access("SHA256SUMS.txt" not in files)
    files["SHA256SUMS.txt"]="".join(digest(v)+"  "+k+"\n" for k,v in sorted(files.items())).encode()
    buffer=BytesIO()
    with ZipFile(buffer,"w") as archive:
        for key,value in files.items():
            archive.writestr(ZipInfo(key),value,compress_type=ZIP_DEFLATED)
    return dict(name=name,content=b64encode(buffer.getvalue()).decode())


def permit(actor, project, steps):
    expected=["consent","enable"]
    require_access(steps==expected[:len(steps)])
    for index,role in enumerate(["R05","R17"]):
        if actor==project+"-"+role and len(steps)==index:
            return expected[index]
    return None


def access(db,store,actor,at,data):
    people=[store.roles["R13"],store.roles["R15"]]
    history=[]
    for value,sha in db.execute("SELECT body,checksum FROM intake_permission WHERE pin=? ORDER BY rowid",(store.pin,)):
        event=document(value,"assignment")
        require_access(digest(value)==sha and event["subject"]==store.subject and event["people"]==people
                       and event["previous"]==fingerprint(history) and live(db,event["actor"])
                       and event["action"] in ("consent","enable")
                       and permit(event["actor"],store.project,[x["action"] for x in history])==event["action"])
        history.append(event)
    expected=permit(actor,store.project,[x["action"] for x in history])
    if actor in people:
        if len(history)==2:
            return None
        require_access(data=={"action":"view"})
        return dict(phase="waiting",account=actor,subject=store.subject,actions=[])
    require_access(actor in [store.project+"-R05",store.project+"-R17"])
    if data=={"action":"view"}:
        return dict(phase="permissions",subject=store.subject,account=actor,actions=[expected] if expected else [],
                    people=people,events=history,source=store.base["sourceSha256"])
    require_access(expected and set(data)=={"action","requestId","subject","reason","previous"}
                   and data["action"]==expected and data["subject"]==store.subject
                   and data["previous"]==[e["id"] for e in history] and exact_text(data["requestId"])
                   and exact_text(data["reason"]) and len(data["reason"])<=500)
    event=dict(actor=actor,action=expected,id=data["requestId"],subject=store.subject,at=_iso(at),
               people=people,previous=fingerprint(history),reason=data["reason"])
    raw=encode(event)
    db.execute("INSERT INTO intake_permission VALUES(?,?,?,?)",(store.pin,expected,raw,digest(raw)))
    return dict(event=event)


def identify(base, *, legacy=False):
    snapshots = base["periods"]
    prior = {x["rowId"]: x for x in snapshots[-1]["missing"]}
    original = {x["Строка"]: x for x in base["originalEam"]}
    result = []
    for row in base["anchors"]:
        identity, delivery = row["identity"], row["oldDelivery"]
        key = identity["rowId"]
        fields = [k for k, v in delivery.items() if not v]
        gap = prior.get(key, {})
        errors = []
        if key not in original:
            errors.append("missing-row")
        else:
            for k, v in row["oldAsset"].items():
                field = "Период ТО" if k == "ТО, мес." else k
                if str(v) != original[key][field]:
                    errors.append(field)
        if not legacy:
            # Equal blanks in both files are still missing required maintenance fields.
            # Use the same assessment as the dated report and keep any additional raw mismatch.
            errors = list(dict.fromkeys([*gap.get("eam", []), *errors]))
        if fields or errors or gap:
            result.append(dict(rowId=key, objectId=identity["tagId"], eq=identity["eq"],
                               tag=identity["tag"], supplier=identity["supplier"], system=identity["system"],
                               missing=fields, criteria=gap.get("reasons", []), eam=errors,
                               originalSha256=fingerprint([delivery, row["oldAsset"], original.get(key)])))
    return result


class Intake:
    def __init__(self, path, pin, auth):
        self.path, self.pin, self.auth = path, pin, auth
        self.base = primary(path, pin)
        self.project = self.base["project"]
        self.managed = auth.has_account(self.project+"-R05")
        self.roles = self.base["accounts"]
        require_access(self.project in ("NPS", "KOT") and self.base["training"] is True
                       and len(self.base["anchors"]) == 48 and
                       self.roles == {r: self.project+"-"+r for r in ("R13", "R14", "R15")})
        self.subject = dict(project=self.project, scopeSha256=pin, edition="2026-11-30", training=True)
        self.gaps = identify(self.base)
        self.original_gaps = identify(self.base, legacy=True)
        self.key = dict(rowId=self.project+"-S001", objectId=self.base["anchors"][0]["identity"]["tagId"],
                        reported=self.base["originalEam"][0]["Актив"],
                        expected=self.base["anchors"][0]["identity"]["asset"])
        require_access(self.key["reported"] == self.key["expected"] + "-R" and self.gaps)
        with storage(auth) as db:
            if self.managed:
                db.execute("CREATE TABLE IF NOT EXISTS intake_permission (pin TEXT, action TEXT, body BLOB, "
                           "checksum TEXT, PRIMARY KEY(pin,action))")
            db.execute("CREATE TABLE IF NOT EXISTS supply_intake (pin TEXT, action TEXT, body BLOB, "
                       "checksum TEXT, PRIMARY KEY(pin,action))")

    def request(self, token, at, data):
        actor = self.auth.resolve_session(token, at=at)
        require_access(self.managed or actor in (self.roles["R13"], self.roles["R15"]))
        key_owner = actor == self.roles["R15"]
        with storage(self.auth) as db, db:
            db.execute("BEGIN IMMEDIATE")
            require_access(primary(self.path,self.pin) == self.base)
            require_access(live(db, actor) and self.auth.resolve_session(token, at=at) == actor)
            if self.managed:
                result=access(db,self,actor,at,data)
                if result is not None:
                    return result
            log = {}
            gaps = self.gaps
            version = "-v2"
            for raw, sha in db.execute("SELECT body,checksum FROM supply_intake WHERE pin=? ORDER BY rowid", (self.pin,)):
                event = document(raw, "event")
                action = event["action"]
                first_id = self.project+"-HO-"+action+"-"+self.pin[:12]
                if not log and action == "inspect" and event["id"] == first_id:
                    # Frozen first-edition requests remain readable with their original bytes.
                    gaps, version = self.original_gaps, ""
                require_access(event["id"] == first_id+version and action not in log)
                require_access(digest(raw) == sha and event["previous"] == fingerprint(list(log.values()))
                               and live(db, event["actor"]) and event["subject"] == self.subject
                               and event["actor"] == self.roles["R15" if event["action"].endswith("Key") else "R13"]
                               and event["sourceSha256"] == self.base["sourceSha256"]
                               and event["rows"] == ([self.key] if event["action"].endswith("Key") else gaps))
                log[event["action"]] = event
            if key_owner:
                require_access("refer" in log)
            order = ["inspect", "refer", "inspectKey", "referKey"]
            scope = order[2:] if key_owner else order[:2]
            rows = [dict(x["identity"], documents=x["sources"]) for x in self.base["anchors"]] if not key_owner else []
            if data["action"] == "lookup":
                require_access(not key_owner and set(data) == {"action","subject","eq"} and data["subject"] == self.subject)
                match, = [r for r in rows if r["eq"] == data["eq"]]
                return match
            if data == {"action": "view"}:
                return dict(phase="baseline", account=actor, subject=self.subject,
                            complete=len(log)==len(order),
                            gaps=[self.key] if key_owner else gaps,
                            periods=[] if key_owner else self.base["periods"], rows=rows,
                            actions=[s for s in scope if s not in log and order.index(s) == len(log)],
                            events=[log[s] for s in scope if s in log], issueAllowed=False)
            if data == {"action": "requestArchive", "subject": self.subject}:
                require_access(not key_owner and len(log)==len(order))
                return export_requests(self.project,log)
            if data == {"action": "exportRequests", "subject": self.subject}:
                require_access(not key_owner and len(log) == len(order))
                return dict(events=log, sourceSha256=self.base["sourceSha256"], periods=self.base["periods"],
                            issueAllowed=False, scope=self.subject)
            action = data["action"]
            require_access(action in scope and set(data) == {"action", "requestId", "subject", "reason"}
                           and data["subject"] == self.subject and exact_text(data["reason"])
                           and exact_text(data["requestId"]))
            if action in log:
                require_access(log[action]["request"] == data)
                return dict(event=log[action], replayed=True)
            require_access(order.index(action) == len(log) and
                           all(x["request"]["requestId"] != data["requestId"] for x in log.values()))
            event = dict(subject=self.subject, id=self.project+"-HO-"+action+"-"+self.pin[:12]+version,
                         action=action, request=data, actor=actor, at=_iso(at), training=True,
                         previous=fingerprint(list(log.values())), sourceSha256=self.base["sourceSha256"],
                         status="open" if action.startswith("refer") else "checked",
                         to=["R03", "R09"] if key_owner else ["R03", "R09", "R12", "R15"],
                         rows=[self.key] if key_owner else gaps, productionApproval=False)
            db.execute("INSERT INTO supply_intake VALUES(?,?,?,?)", (self.pin, action, encode(event), fingerprint(event)))
            return dict(event=event, replayed=False)
