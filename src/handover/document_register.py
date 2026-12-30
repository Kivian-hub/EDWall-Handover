"""Append-only links scoped to the configured Server register and revision."""

from base64 import b64encode
from contextlib import closing
from datetime import datetime
from hashlib import sha256
from html import escape
from http import HTTPStatus
import json
from pathlib import Path
import re

from .decision_server import response
from .ui_theme import AUTO_DARK_CSS, display_query, parse_preferences

SCHEMA = "edwall.document-links.v1"
LIMIT = 32 * 1024 * 1024
FIELDS = {"id", "parent", "tag", "document", "revision", "origin", "module", "sha256",
          "page", "fragment", "locator", "note", "author", "at", "action"}
FIXED = {"tag", "document", "revision", "origin", "sha256", "page", "fragment", "locator"}
HERE = Path(__file__).with_name("portable")


def _require(value):
    if not value:
        raise ValueError("invalid-register")


def _text(value, limit=512, optional=False, multiline=False):
    _require(isinstance(value, str) and (optional or value.strip())
             and len(value.encode("utf-16-le")) <= 2 * limit
             and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", value)
             and (multiline or not re.search(r"[\r\n\t]", value)))


def _encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _checksum(data):
    return sha256(_encode(data).encode("utf-8")).hexdigest()


def _distinct(pairs):
    obj = dict(pairs)
    _require(len(pairs) == len(obj))
    return obj


def validate_editions(items):
    _require(isinstance(items,list) and len(items)<=150000)
    seen=set()
    for item in items:
        _require(isinstance(item,dict) and item.keys()-{"sequence"}=={"document","revision","sha256","publication","at","author","number"})
        if "sequence" in item:
            _require(isinstance(item["sequence"],str) and re.fullmatch(r"[1-9][0-9]{0,8}",item["sequence"]))
        for k,v in item.items():
            _require(isinstance(v,str) and len(v.encode("utf-16-le"))<=1024 and
                    (k=="revision" or v.strip()) and not re.search(r"[\x00-\x1f\x7f-\x9f]",v))
        _require(re.fullmatch("[a-f0-9]{64}",item["sha256"]))
        datetime.fromisoformat(item["at"].replace("Z","+00:00"))
        key=tuple(item[k] for k in ("document","revision","sha256","publication"))
        _require(key not in seen)
        seen.add(key)


def _validate(registry, project, allowed):
    _require(isinstance(registry, dict) and registry.keys()-{"editions"} == {"schema", "project", "events"})
    validate_editions(registry.get("editions",[]))
    _require(registry["schema"] == SCHEMA and registry["project"] == project)
    _require(isinstance(registry["events"], list) and len(registry["events"]) <= 150000)
    by_id = {}
    for item in registry["events"]:
        _require(isinstance(item, dict) and item.keys() == FIELDS)
        _text(item["id"], 1024)
        _text(item["parent"], 1024, optional=True)
        _text(item["tag"])
        _text(item["document"])
        _require(item["id"] not in by_id and item["tag"] in allowed)
        for field in ("revision", "author", "locator"):
            _text(item[field], optional=True)
        for field in ("note", "fragment"):
            _text(item[field], 4096, optional=True, multiline=True)
        _text(item["sha256"], 64, optional=True)
        _require(not item["sha256"] or re.fullmatch(r"[0-9a-f]{64}", item["sha256"]))
        page = item["page"]
        _require(page is None or (type(page) is int and 0 < page < 2**53))
        _text(item["at"], 64, optional=True)
        if item["at"]:
            _require(re.match(r"^\d{4}-\d\d-\d\dT", item["at"]))
            datetime.fromisoformat(item["at"].removesuffix("Z"))
        _require(item["module"] in ("Hub", "Audit", "3D", "Handover"))
        _require(item["origin"] in ("manual", "mention"))
        if item["parent"]:
            parent = by_id.get(item["parent"])
            _require(parent and all(item[k] == parent[k] for k in FIXED))
            _require(item["action"] in ("confirm", "reject", "remove") and item["author"].strip() and item["at"])
        else:
            _require(item["action"] == ("found" if item["origin"] == "mention" else "linked"))
        by_id[item["id"]] = item


def _checked_pdf_links(events, start):
    """Allow a new PDF source only with a single checked Audit decision."""
    roots, tips = {}, {}
    new = set()
    for index, event in enumerate(events):
        parent, identity = event["parent"], event["id"]
        root = roots[parent] if parent else identity
        roots[identity] = root
        if not root.startswith(("pdf:", "review-pdf:")):
            continue
        if index >= start:
            new.add(root)
        leaves = tips.setdefault(root, set())
        leaves.discard(parent)
        leaves.add(identity)
    for root in new:
        _require(len(tips[root]) == 1)
    leaves = {identity for root in new for identity in tips[root]}
    for event in events:
        if event["id"] in leaves:
            _require(event["id"].startswith("checked:" + roots[event["id"]] + "#")
                     and roots[event["id"]].startswith("review-pdf:")
                     and event["module"] == "Audit" and event["action"] == "confirm")


class DocumentRegister:
    def __init__(self, workspace, snapshot):
        self.workspace = workspace
        self.peer = None
        self.entries = [dict(tag=e["tag"],classId=e.get("classId") or "",properties=[
            {k:v[k] for k in ("attributeId","value","unit")} for v in e.get("properties",[])],
            retired=any(v.get("attributeId","").lower() in ("status","lifecycle") and
                        str(v.get("value")).lower() in ("retired","decommissioned","выведено")
                        for v in e.get("properties",[]))) for e in snapshot["entries"]]
        self.tags = frozenset(entry["tag"] for entry in snapshot["entries"])
        project = snapshot["projectId"]
        self.project = "Training project 01" if project == "HO-SYN-01" else project
        self.scope = _checksum([project, snapshot["revision"], snapshot["sources"]])
        with closing(workspace._db()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS document_editions(scope TEXT PRIMARY KEY, body TEXT NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS document_links (
                scope TEXT NOT NULL, link_id TEXT NOT NULL, event TEXT NOT NULL, operator TEXT NOT NULL,
                saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(scope, link_id))""")

    def connect(self, revision):
        from .hub_client import connect
        self.peer = connect("Handover",self.project)
        if self.peer:
            self.delivery=dict(revision=str(revision),tags=sorted(self.tags),entries=self.entries)
            self.peer.queue(self.delivery)
            self.peer.start()

    def sources(self):
        result={"Handover":dict(data=self.delivery)}
        for source in ("Standard","3D"):
            item=self.peer.received(source)
            if item:
                item["data"].pop("workbook",None)
                if source=="3D":
                    item["data"]["records"]=[r for r in item["data"]["records"] if r["tag"] in self.tags]
                result[source]=item
        return result

    def shared(self):
        row = self.peer.received("Audit")
        events = [] if not row else row["data"]["events"]
        registry = {"schema": SCHEMA, "project": self.project,
                    "events": [e for e in events if e["tag"] in self.tags]}
        if row and row["data"].get("editions"):
            registry["editions"]=row["data"]["editions"]
        _validate(registry,self.project,self.tags)
        _checked_pdf_links(registry["events"],0)
        return {"registry":registry,"sha256":_checksum(registry)}

    def current(self, db):
        events = [json.loads(row[0]) for row in db.execute(
            "SELECT event FROM document_links WHERE scope=? ORDER BY rowid", (self.scope,))]
        registry = {"schema": SCHEMA, "project": self.project, "events": events}
        editions=db.execute("SELECT body FROM document_editions WHERE scope=?",(self.scope,)).fetchone()
        if editions:
            registry["editions"]=json.loads(editions[0])
        _validate(registry, self.project, self.tags)
        return {"registry": registry, "sha256": _checksum(registry)}

    def save(self, environ, user):
        _require(environ.get("CONTENT_TYPE", "").split(";")[0].strip() == "application/json")
        size = int(environ.get("CONTENT_LENGTH") or 0)
        _require(0 < size <= LIMIT)
        data = environ["wsgi.input"].read(size)
        _require(len(data) == size)
        env = json.loads(data.decode("utf-8"), object_pairs_hook=_distinct)
        _require(isinstance(env, dict) and env.keys() == {"base", "registry", "sha256"})
        next_state = env["registry"]
        _validate(next_state, self.project, self.tags)
        _require(_checksum(next_state) == env["sha256"])
        with closing(self.workspace._db()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = self.current(db)
            if old["sha256"] == env["sha256"]:
                return old
            if env["base"] != old["sha256"]:
                return None
            before=old["registry"].get("editions",[])
            after=next_state.get("editions",[])
            _require(after[:len(before)]==before)
            if after:
                db.execute("INSERT OR REPLACE INTO document_editions VALUES (?,?)",(self.scope,_encode(after)))
            events = old["registry"]["events"]
            _require(_encode(next_state["events"][:len(events)]) == _encode(events))
            _require(all(event["module"] != "3D" for event in next_state["events"][len(events):]))
            _checked_pdf_links(next_state["events"], len(events))
            db.executemany("INSERT INTO document_links(scope, link_id, event, operator) VALUES (?,?,?,?)",
                           ((self.scope, item["id"], _encode(item), user) for item in next_state["events"][len(events):]))
            result = self.current(db)
            _require(result["sha256"] == env["sha256"])
            return result

    def serve(self, environ, start_response, user, writable):
        method = environ.get("REQUEST_METHOD")
        if environ.get("PATH_INFO") == "/collab/documents":
            if method == "GET":
                return self.page(environ, start_response)
            return response(start_response, HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method-not-allowed"})
        if self.peer:
            if method != "GET":
                return response(start_response, HTTPStatus.FORBIDDEN, {"error":"write-forbidden"})
            return response(start_response, HTTPStatus.OK, {
                "documentLinks": self.shared(), "writable": False, "tags":sorted(self.tags),
                "sources":self.sources(),"hub": self.peer.status()})
        if method == "GET":
            with closing(self.workspace._db()) as db:
                value = self.current(db)
        elif method == "POST" and writable:
            try:
                value = self.save(environ, user)
            except (ValueError, RecursionError, OverflowError):
                return response(start_response, HTTPStatus.BAD_REQUEST, {"error": "invalid-register"})
            if value is None:
                return response(start_response, HTTPStatus.CONFLICT, {"error": "changed"})
        elif method == "POST":
            return response(start_response, HTTPStatus.FORBIDDEN, {"error": "write-forbidden"})
        else:
            return response(start_response, HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method-not-allowed"})
        return response(start_response, HTTPStatus.OK, {
            "documentLinks": value, "writable": writable, "tags": sorted(self.tags)
        })

    def page(self, environ, start_response):
        lang, theme = parse_preferences(environ)
        ru = lang == "ru"
        title = "Связи с документами" if ru else "Document links"
        back = "К совместной работе" if ru else "Back to collaboration"
        scope = ("Доступные теги текущей редакции" if ru else "Available tags in this revision")
        count = len(self.tags)
        tags = ", ".join(sorted(self.tags)[:100])
        script = "\n".join((HERE / f).read_text(encoding="utf-8")
                           for f in ("document-register.js", "pdf-reader.js", "offline-ocr.js", "pdf-review.js", "server_register.js"))
        digest = b64encode(sha256(script.encode()).digest()).decode()
        csp = ("default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; "
               "form-action 'none'; connect-src 'self'; worker-src blob:; script-src 'sha256-" + digest + "' 'wasm-unsafe-eval'")
        css = (HERE / "tokens.css").read_text(encoding="utf-8") + AUTO_DARK_CSS
        html = (f'<!doctype html><html lang="{lang}" data-theme="{theme}"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{title} · EDWall Handover</title><style>{css}'
                'body{font:16px/1.55 system-ui;color:var(--ink);background:var(--paper);overflow-wrap:anywhere}'
                'main{margin:2em auto;padding:1em;max-width:58rem;background:var(--surface)}a{color:var(--accent)}'
                'button{font:inherit;padding:.65em 1em;color:var(--on);background:var(--accent);border:none}'
                '</style></head><body><main>'
                f'<a href="/collab{escape(display_query(environ))}">{back}</a><h1>{title}</h1>'
                f'<p>{scope} ({count}) · {escape(tags)}{"…" if count > 100 else ""}</p>'
                f'<div id="register"></div><div id="pdf"></div><p role="status"></p></main><script>{script}</script></body></html>')
        data = html.encode()
        start_response("200 OK", [("Content-Type", "text/html; charset=utf-8"), ("Cache-Control", "no-store"),
                                  ("Content-Length", str(len(data))), ("Content-Security-Policy", csp),
                                  ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "same-origin")])
        return [data]
