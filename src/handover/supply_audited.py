"""Supply delivery based on the actual Contracts, asset-owner and Audit transfers."""
from datetime import datetime, timezone
from .addressed import document, is_digest
from .epc_review import by_key, timestamp
from .epc_workflow import require_access as check
from .scoped import fingerprint
from .supply import DOCUMENTS, validate_content
from .supply_exchange import Exchange, Files
from .supply_operating import OperatingReview
from .supply_workflow import SupplyReview, STEPS


def verified_owner(order, files, pin):
    report = files.json("R13")
    code = order.code
    check(report["project"] == code and report["training"] is True and report["actor"] == code+"-R13"
          and dict(report, actor=code+"-R15") == files.json("R15") and report["imported"] == 0
          and report["issueAllowed"] is False and report["productionApproval"] is False
          and report["scope"] == dict(project=code, training=True, scopeSha256=pin, profile="operating")
          and report["after"] == order.exchange.pins["Supply/EAM.csv"]
          and report["before"] == order.owner.pins["eam-reviewed.csv"]
          and report["reviewed"] == order.eam and report["responses"] == list(order.replies.values()))
    events = report["events"]
    check(len(events) == len(OperatingReview.steps))
    parent = order.forward
    for n, (action, role) in enumerate(OperatingReview.steps.items()):
        e = events[n]
        proof = e["proof"]
        check(e["action"] == action and e["actor"] == code+"-"+role and e["training"] is True
              and e["productionApproval"] is False and e["request"]["subject"] == report["scope"]
              and e["previous"] == fingerprint(events[:n]) and proof["previousEvent"] == parent["id"]
              and timestamp(parent["at"]) <= timestamp(e["at"]) <= datetime.now(timezone.utc)
              and proof["scope"] == order.after and proof["before"] == report["before"]
              and proof["after"] == report["after"] and proof["checked"] == 48
              and proof["ownerReview"] == order.owner.pin and proof["prior"] == order.report["held"]
              and proof["issueAllowed"] is False and proof["imported"] == 0)
        parent = e
    check(events[1]["proof"]["unresolved"] == [] and events[1]["proof"]["verified"] == 48
          and report["result"] == events[-1]["proof"] and report["result"]["eligible"] == 48
          and report["result"]["documents"] == 144 and report["result"]["fullRecheck"] is True)
    return events


def bind_audit(order, audit):
    decisions, supply = audit.json("decisions"), audit.json("supply")
    return validate_audit(order, decisions, supply, attach=True)


def validate_audit(order, decisions, supply, *, attach=False):
    """Check the complete transfer against independent grounds before attaching any rows."""
    code = order.code
    error = audit_acceptance_error(code, decisions, supply)
    if error:
        check(False, error)
    check(decisions["training"] is supply["training"] is True and decisions["acceptedByCustomer"] is False
          and decisions["project"] == supply["projectCode"] == code and decisions["edition"] == "02"
          and decisions["supplySha256"] == order.after == supply["sourceSha256"],
          "Audit supply metadata or checksum mismatch")
    check(supply["complete"] is True and supply["excluded"] == [],
          f"Incomplete or excluded Audit supply cannot enter Handover: excluded={supply.get('excluded')}")
    history = decisions["history"]
    steps = [("reconcile","R03","checked"), ("review","R02","verified"),
             ("approve","R05","approved"), ("release","R05","issued")]
    check(len(history) == len(steps))
    for n, (action,role,status) in enumerate(steps):
        h = history[n]
        check(h["action"] == action and h["role"] == role and h["actor"] == code+"-"+role
              and h["status"] == status and h["target"] == "supply" and h["count"] == 48
              and h["project"] == code and h["ref"] == history[0]["ref"]
              and is_digest(h["evidence"]) and h["evidence"] == history[0]["evidence"]
              and (not n or h["parent"] == history[n-1]["id"])
              and timestamp((history[n-1] if n else order.last)["at"]) <= timestamp(h["at"])
              <= datetime.now(timezone.utc))
    rows, mirror = by_key(decisions["rows"], "row"), by_key(supply["items"], "line")
    check(order.by_id.keys() == rows.keys() == mirror.keys())
    for key in ("relations", "criticalIssues"):
        check(decisions[key] == [v for m in decisions["rows"] for v in m[key]])
    critical = by_key(decisions["criticalIssues"], "id")
    check(critical[code+"-H001"]["scope"] == code+"-S001")
    returns = order.exchange.json("returns")
    projected = {}
    for item in order.items:
        key = item["rowId"]
        row, copy = rows[key], mirror[key]
        check(row["status"] == "accepted",
              f"Unaccepted Audit row {key} (status={row.get('status')!r}) cannot enter Handover")
        check(row["actor"] == h["actor"] and row["at"] == h["at"] and row["page"] == 1
              and row["decision"] == copy["decisionId"] == h["id"]+"-"+key
              and row["objectId"] == copy["id"] == item["tagId"]
              and row["history"]["events"] == item["events"] and row["history"]["approval"] == item["approval"]
              and row["history"]["corrections"] == item["history"]
              and row["history"]["returns"] == [ev["id"] for ev in returns.values()
                                                  if any(r["rowId"] == key for r in ev["rows"])]
              and row["source"] == dict(original=order.before, request=item["events"]["request"], supplySha256=order.after)
              and all(row[k] == item[k] for k in ("tag","equipment","serial","supplier","globalId","document","documentSha256"))
              and all(row[k] == copy[k] for k in ("tag","equipment","serial","documents","relations"))
              and copy["evidenceSha256"] == fingerprint(row))
        docs = [dict(file=item[k],kind=k,page=1,sha256=item[k+"Sha256"]) for k in DOCUMENTS]
        check(row["documents"] == docs and row["document"] == item["passport"]
              and row["documentSha256"] == item["passportSha256"])
        for issue in row["criticalIssues"]:
            old, proof = issue["before"], issue["proof"]
            check(old["ID"] == item["tagId"] and issue["id"] == old["Вопрос"] and issue["scope"] == key
                  and issue["status"] == "verified" and proof["checks"] == item["events"]
                  and proof["documents"] == docs and proof["uniqueKey"] == [item[k] for k in ("tagId","eq","serial","order")])
        links = [dict(kind="DocTag",page=1,sha256=d["sha256"],source=d["file"],status="verified",
                      target=item["tagId"]) for d in docs]
        links.append(dict(kind="Equipment",serial=item["serial"],source=item["tagId"],target=item["eq"],status="verified"))
        check(row["relations"][:4] == links)
        for relation in row["relations"][4:]:
            source = relation["source"]
            party = source["Подрядчик"]
            check(relation["status"] == "historical" and relation["scope"] == "2026-11-30"
                  and party in ("A","B") and source["Пакет"] == code+"-DS-202611-02-"+party
                  and (relation["kind"] == "TagTag" and item["tag"] in (source["Откуда"], source["Куда"])
                       or relation["kind"] in ("DocTag","DocDoc") and source["ID"] == item["tagId"]))
        # Never project unpublished historical DS relations to a customer or EAM reader.
        projected[key] = dict(rowId=key, tagId=row["objectId"], tag=row["tag"], eq=row["equipment"],
                             serial=row["serial"], supplier=row["supplier"], status=row["status"],
                             actor=row["actor"], decision=row["decision"], at=row["at"], complete=True,
                             open=[], supplySha256=order.after, evidenceSha256=copy["evidenceSha256"],
                             documentSha256=row["documentSha256"], relations=links,
                             historicalLinks=len(row["relations"])-len(links),
                             verifiedIssues=[v["id"] for v in row["criticalIssues"]])
    if attach:
        for item in order.items:
            item["audit"] = projected[item["rowId"]]
    return history


def audit_acceptance_error(code, decisions, supply):
    """Return the first reason an Audit package cannot enter Handover, or None."""
    if not isinstance(decisions, dict) or not isinstance(supply, dict):
        return "Audit package is not readable"
    if decisions.get("project") != code or supply.get("projectCode") != code:
        return f"Audit package project does not match {code}"
    if supply.get("complete") is not True or supply.get("excluded") != []:
        return f"Incomplete or excluded Audit supply cannot enter Handover: excluded={supply.get('excluded')}"
    rows = decisions.get("rows")
    if not isinstance(rows, list) or not rows:
        return "Audit decisions do not contain rows"
    for row in rows:
        if not isinstance(row, dict) or ("row" not in row and "rowId" not in row) or "status" not in row:
            return "Audit decisions contain an invalid row"
        if row.get("status") != "accepted":
            return f"Unaccepted Audit row {row.get('row') or row.get('rowId')} (status={row.get('status')!r}) cannot enter Handover"
    items = supply.get("items")
    if not isinstance(items, list) or len(items) != 48 or len(rows) != len(items):
        return "Expected 48 decisions and 48 supply lines"
    if (supply.get("schema") != "edwall.audit.accepted-supply/1" or decisions.get("edition") != "02"
            or decisions.get("training") is not True or supply.get("training") is not True
            or decisions.get("acceptedByCustomer") is not False):
        return "Unexpected Audit edition or scope"
    pin = supply.get("sourceSha256")
    if not is_digest(pin) or decisions.get("supplySha256") != pin:
        return "Supply checksums do not match"
    try:
        original = by_key(rows, "row")
        mirror = by_key(items, "line")
        if original.keys() != mirror.keys():
            return "Decision and supply line identifiers do not match"
        for key, row in original.items():
            item = mirror[key]
            if (row["source"]["supplySha256"] != pin or item["evidenceSha256"] != fingerprint(row)
                    or row["decision"] != item["decisionId"] or row["objectId"] != item["id"]
                    or any(row[k] != item[k] for k in ("tag", "equipment", "serial", "documents", "relations"))):
                return "Decision evidence does not match the supply line"
    except (ValueError, KeyError, TypeError, RecursionError):
        return "Missing, invalid or duplicate supply line"
    return None


class AuditedSupply(SupplyReview):
    steps = dict(STEPS, routeHub="R13")
    sequence = tuple(steps)

    def audit_preflight(self, token, at, data):
        actor = self.auth.resolve_session(token, at=at)
        check(actor == self.project+"-R13" and isinstance(data, dict))
        if set(data) == {"decisions.json", "supply.json"}:
            decisions, supply = data["decisions.json"], data["supply.json"]
        elif set(data) == {"decisions", "supply"}:
            decisions, supply = data["decisions"], data["supply"]
        else:
            return dict(ok=False, diagnostic="Audit package is not readable", rows=0, accepted=0, imported=0)
        rows = decisions.get("rows") if isinstance(decisions, dict) else None
        accepted = sum(1 for row in rows if isinstance(row, dict) and row.get("status") == "accepted") if isinstance(rows, list) else 0
        try:
            order = Exchange(self.grounds, self.approval["grounds"])
            check(order.code == self.project)
            validate_audit(order, decisions, supply)
            error = None
        except (PermissionError, ValueError, KeyError, IndexError, TypeError, AttributeError,
                OSError, OverflowError, RecursionError):
            error = (audit_acceptance_error(self.project, decisions, supply)
                     or "Check the original supply, issue history, documents and links")
        return dict(ok=error is None, diagnostic=error or "", rows=len(rows) if isinstance(rows, list) else 0,
                    accepted=accepted, imported=0)

    def load_dossier(self):
        refs = document(self.read(self.path, self.pin), "approval")
        root = self.path.parent.parent
        check(refs["training"] is True and refs["project"] == root.name)
        self.grounds = root / "grounds/pins.json"
        order = Exchange(self.grounds, refs["grounds"])
        self.sources = [order.baseline, order.exchange, order.owner, order.prior,
                        Files(root/"operating", refs["operating"]), Files(root/"audit", refs["audit"])]
        owners = verified_owner(order, self.sources[-2], refs["grounds"])
        audit = self.sources[-1]
        history = bind_audit(order, audit)
        self.approval = refs
        self.documents = order.documents
        key = order.review["resolution"]
        resolution = dict(rowId=key["row"], actor=key["actor"], old=key["rejected"], asset=key["accepted"],
                          basis=key["reason"], sha256=order.owner.pins["resolution.json"], id=key["id"],
                          caseId=key["caseId"], at=key["at"], before=key["before"], after=key["after"])
        prior = [order.prior.json(name) for name in ("inspect","refer","inspectKey","referKey")]
        check([v["actor"] for v in prior] == [order.code+"-R13"]*2+[order.code+"-R15"]*2
              and all(v["sourceSha256"] == order.before and v["training"] is True for v in prior))
        flow = [dict(id=e["id"],actor=e["actor"],at=e["at"],action=e["action"],evidenceSha256=fingerprint(e))
                for e in [*prior,*order.review["events"],*order.events,*owners,*history]]
        self.policy = dict(schema="handover.supply/1", project=order.code, edition="02", complete=True, training=True,
                           baseline=order.base, items=order.items, eam=order.eam, resolution=resolution,
                           sourceSha256=order.before, supplySha256=order.after, auditSha256=audit.pins["decisions.json"],
                           flow=flow)
        self.items = validate_content(self.policy)
        self.registry = None
        self.required = {self.grounds: refs["grounds"], self.path: self.pin}
        for files in self.sources:
            self.required[files.index] = files.pin
            for name, h in files.pins.items():
                if files is order.baseline and name not in ("07_3D/"+order.code+".ifc", "11_Roles/Supply/Supply.xlsx",
                    "11_Roles/Supply/EAM.csv", *("11_Roles/DS/R14/"+n+".csv" for n in ("Calendar","Responses","Comments")),
                    *(entry["path"] for r in order.replies.values() for entry in r["before"])):
                    continue
                check((files.root/name).resolve().is_relative_to(files.root))
                self.required[files.root/name] = h

    def verify(self):
        for file, h in self.required.items():
            self.read(file,h)

    def pdf(self, pin):
        check(pin in self.docs)
        return self.documents[pin]
