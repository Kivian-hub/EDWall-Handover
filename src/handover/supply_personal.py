"""Private saved report settings; scope, decision and current access are checked on every open."""
from base64 import b64encode

from .addressed import digest, document
from .auth import _iso
from .epc_workflow import require_access as check
from .followup import encode
from .intake import exact_text
from .scoped import fingerprint
from .supply_reports import report

ACTIONS = {"buildView","saveView","openView","exportView","listViews","makeLink","followLink","downloadLink"}
TABLE = """CREATE TABLE IF NOT EXISTS personal_reports (
 scope TEXT NOT NULL, actor TEXT NOT NULL, name TEXT NOT NULL, body BLOB NOT NULL, checksum TEXT NOT NULL,
 PRIMARY KEY(scope,actor,name))"""


def verify_link(value, subject, expected):
    check(value==dict(expected,subject=subject))


def group_rows(rows,key):
    check(exact_text(key) and any(key in row for row in rows))
    groups={}
    for i,row in enumerate(rows):
        label=row.get(key)
        check(label is None or type(label) in (str,int,bool,float))
        groups.setdefault(str(label) if label is not None else "—",[]).append(i)
    return [dict(value=k,indices=indices) for k,indices in groups.items()]


def sources_for(code,label,rows):
    field={"R13-G18-1":"subsystem","R13-G18-2":"date","R13-G18-3":"date",
           "R14-G19-1":"period","R14-G19-2":"period","R14-G19-3":"Требование",
           "R15-G20-1":"classId","R15-G20-2":"date"}[code]
    matching=[i for i,r in enumerate(rows) if r[field]==label]
    check(matching)
    return list(range(matching[0]+1)) if code=="R14-G19-2" else matching


def make_view(store, role, events, query):
    keys={"id","filter","columns"}
    check(set(query) in (keys,keys|{"group"}) and exact_text(query["id"]) and query["id"].startswith(role+"-"))
    filters = query["filter"]
    allowed = {"R13":{"system","subsystem"}, "R15":{"system","subsystem","classId","asset"},
               "R14":{"asOf"}}[role]
    check(isinstance(filters, dict) and set(filters) <= allowed and all(exact_text(v) for v in filters.values()))
    result = report(store, role, events, dict(action="analytics",subject=store.subject), filters)
    panel, = [v for v in result["views"] if v["id"] == query["id"]]
    columns = query["columns"]
    check(type(columns) is list and len(set(columns))==len(columns)
          and all(exact_text(c) and any(c in row for row in panel["rows"]) for c in columns))
    records = panel["rows"]
    if columns:
        panel = dict(panel,rows=[{k:v for k,v in row.items() if k in columns} for row in records])
    extra={}
    if "group" in query:
        group=query["group"]
        check(isinstance(group,str))
        extra["groups"]=group_rows(records,group) if group else []
        if "-G" in panel["id"]:
            extra["points"]=[sources_for(panel["id"],p["label"],records) for p in panel["chart"]]
    return dict(view=panel, sources=records, query=query, subject=store.subject, actor=store.accounts[role],**extra,
                unit=panel["unit"], sourceSha256=store.policy["supplySha256"], approval=store.policy["auditSha256"],
                history=fingerprint([e for e in store.view(role,events)["events"] if e["action"] != "routeHub"]), redistribution=False, training=True)


def personal(store, db, role, data, events, at, *, active=None):
    check(data["subject"] == store.subject and "trial" in events and "routeHub" in store.sequence)
    actor = store.accounts[role]
    action = data["action"]
    db.execute(TABLE)
    if action == "listViews":
        check(set(data)=={"action","subject"})
        return dict(actor=actor, names=[r[0] for r in db.execute(
            "SELECT name FROM personal_reports WHERE scope=? AND actor=? ORDER BY name",(store.pin,actor))])
    if action == "buildView":
        check(set(data)=={"subject","action","query"})
        return make_view(store,role,events,data["query"])
    supplied=None
    if action in ("followLink","downloadLink"):
        check(set(data)=={"subject","action","reference"})
        supplied=data["reference"]
        check(isinstance(supplied,dict) and supplied.get("actor")==actor and supplied.get("subject")==active)
        data=dict(action=action,subject=store.subject,name=supplied.get("name"))
    check(exact_text(data["name"]) and len(data["name"])<=100 and data["name"].isprintable())
    keys = store.pin, actor, data["name"]
    row = db.execute("SELECT body,checksum FROM personal_reports WHERE scope=? AND actor=? AND name=?",keys).fetchone()
    if action == "saveView":
        check(set(data)=={"subject","action","query","name","requestId"} and exact_text(data["requestId"]))
        if row is None:
            view = make_view(store,role,events,data["query"])
            event = dict(id=actor+"-view-"+fingerprint(data)[:16], request=data, at=_iso(at), actor=actor,
                         subject=store.subject, result=fingerprint(view), recipient=actor)
            db.execute("INSERT INTO personal_reports VALUES(?,?,?,?,?)", (*keys,encode(event),fingerprint(event)))
            return dict(event=event,replayed=False)
    else:
        check(set(data)=={"subject","action","name"})
    check(row and digest(row[0])==row[1])
    event = document(row[0],"saved-view")
    check(event["actor"]==actor and event["subject"]==store.subject and event["request"]["name"]==data["name"])
    if action=="saveView":
        check(event["request"]==data)
        return dict(event=event,replayed=True)
    view = make_view(store,role,events,event["request"]["query"])
    check(event["result"]==fingerprint(view))
    if supplied is not None or action=="makeLink":
        reference=dict(actor=actor,subject=active,name=data["name"],result=event["result"],id=event["id"])
        if action=="makeLink":
            raw=encode(reference)
            return dict(name=event["id"]+"-link.json",sha256=digest(raw),content=b64encode(raw).decode())
        verify_link(supplied,active,reference)
    if action in ("openView","followLink"):
        return dict(event=event,content=view)
    check(action in ("exportView","downloadLink"))
    raw = encode(view)
    return dict(name=event["id"]+".json",sha256=digest(raw),content=b64encode(raw).decode())
