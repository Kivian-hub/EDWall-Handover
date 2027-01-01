"""Post-return inspection by the asset owner and separate information manager."""
from base64 import b64encode

from .addressed import digest
from .epc_review import timestamp
from .epc_workflow import require_access
from .followup import encode
from .supply_exchange import Exchange
from .supply_ledger import NamedActions


class OperatingReview(NamedActions):
    profile = "operating"
    steps = {"receiveOP":"R15", "recheckOP":"R15", "referOP":"R15",
             "receiveSupply":"R13", "recheckSupply":"R13", "routeSupply":"R13"}

    def load(self):
        self.order = Exchange(self.path, self.pin)
        self.reply = list(self.order.replies.values())
        self.after = self.order.exchange.pins["Supply/EAM.csv"]
        self.before = self.order.owner.pins["eam-reviewed.csv"]
        require_access(self.before != self.after)

    def result(self, action, log, at):
        order = self.order
        require_access(timestamp(order.last["at"]) <= timestamp(at))
        rows = [dict(caseId=r["caseId"], rowId=r["rowId"], objectId=r["objectId"], asset=r["asset"],
                     reply=r["id"], decision=r["decision"], recheck=r["recheck"], actor=r["actor"],
                     before=r["before"], sha256=r["sha256"], period=r["period"], criticality=r["criticality"],
                     owner=r["owner"], maintenance=r["maintenance"], page=r["page"]) for r in self.reply]
        evidence = dict(before=self.before, after=self.after, scope=order.after, checked=48, imported=0,
                        prior=order.report["held"], ownerReview=order.owner.pin, issueAllowed=False,
                        previousEvent=log[-1]["id"] if log else order.forward["id"], received=rows)
        if action == "recheckOP":
            evidence.update(fullRecheck=True, fields=10, verified=48, unresolved=[], status="checked-for-review")
        if action == "referOP":
            evidence.update(recipient=self.project+"-R13", status="forwarded")
        if action in ("recheckSupply", "routeSupply"):
            evidence.update(fullRecheck=True, eligible=48, suppliers={"V01":24,"V02":24},
                            asBuilt=order.transfer["asBuiltSha256"], resolution=order.transfer["resolutionSha256"],
                            source=order.before, documents=len(order.documents), auditRequired=True)
        if action == "routeSupply":
            evidence.update(recipient=self.project+"-R09", status="returned-for-audit", productionApproval=False)
        return evidence

    def view(self, role, log):
        require_access(role == "R15" or len(log) >= 3)
        items = self.order.items if role == "R13" or len(log) >= 2 else [
            self.order.by_id[k] for k in self.order.replies]
        return dict(events=log, issueAllowed=False, held=self.order.report["held"] if len(log) < 2 else [],
                    gaps=[dict(rowId=v["rowId"], objectId=v["tagId"], system=v["system"],
                               criteria=[v["tag"],v["eq"],v["asset"],v["classId"],v["model"],v["serial"],
                                         v["criticality"],v["period"],v["owner"],v["maintenance"]]) for v in items],
                    replies=self.reply)

    def read(self, role, data, log):
        if data["action"] == "document":
            require_access(set(data) == {"subject","action","sha256"} and (role == "R15" or len(log) >= 3))
            match, = [r for r in self.reply if r["sha256"] == data["sha256"]]
            raw = self.order.documents[match["sha256"]]
            return dict(name=match["rowId"]+"-OP.pdf",sha256=digest(raw),content=b64encode(raw).decode())
        require_access(data == {"action":"report","subject":self.subject}
                       and len(log) == len(self.steps))
        return dict(training=True, project=self.project, events=log, actor=self.project+"-"+role,
                    before=self.before, after=self.after, responses=self.reply, scope=self.subject,
                    reviewed=self.order.eam, imported=0, productionApproval=False, issueAllowed=False,
                    result=log[-1]["proof"])
