"""Issue an independent register and make two separate, addressed December presentations."""
from base64 import b64encode
from .addressed import digest
from .epc_review import timestamp
from .epc_workflow import require_access as check
from .followup import encode
from .supply_current import Current
from .supply_ledger import NamedActions


class Monthly(NamedActions):
    profile = "monthly"
    steps = dict(receiveRegisters="R13",checkRegisters="R13",issueRegisters="R13",
                 presentA="R13",inspectA="R14",decideA="R14",
                 presentB="R13",inspectB="R14",decideB="R14",routeMonth="R13")

    def load(self):
        if not hasattr(self,"current"):
            self.current = Current(self.path,self.pin)
        self.current.verify()

    def derive(self,data,log,at):
        action = data["action"]
        if action[-1:] not in ("A","B"):
            return super().derive(data,log,at)
        party = self.current.parties[action[-1]]
        details = dict(data)
        check(details.pop("archiveSha256")==party["archiveSha256"])
        if action.startswith("decide"):
            check(details.pop("outcome") in ("accepted","rejected"))
        event = super().derive(details,log,at)
        event["request"] = data
        if action.startswith("decide"):
            event["proof"]["status"] = data["outcome"]
            event["proof"]["recipient"] = self.project+"-R13"
        return event

    def result(self,action,log,at):
        current = self.current
        check(timestamp(current.gate["at"])<=timestamp(at))
        previous = log[-1]["id"] if log else current.summary["release"]
        if action.endswith("Registers"):
            return dict(current.summary,previousEvent=previous,recipient=self.project+"-R13",
                        status={"receiveRegisters":"received","checkRegisters":"verified","issueRegisters":"issued"}[action])
        if action=="routeMonth":
            return dict(previousEvent=previous,recipient="Hub",project=self.project,training=True,
                        externalTransmission=False,productionApproval=False,registry=current.summary,
                        decisions=[dict(e["proof"],actor=e["actor"],id=e["id"],at=e["at"])
                                   for e in log if e["action"].startswith("decide")])
        party = current.parties[action[-1]]
        check(timestamp(party["approval"]["at"])<=timestamp(at))
        fixes = [{k:r[k] for k in ("id","table","field","document","page","value","object","answer","recheck",
                                    "reviewer","author","before","sha256")} for r in party["changes"]]
        status = "presented" if action.startswith("present") else "checked"
        return dict(package=party["package"],previousEvent=previous,hashes=party["hashes"],counts=party["counts"],
                    approval=party["approval"],scopeSha256=party["scopeSha256"],archiveSha256=party["archiveSha256"],
                    recipient=self.project+"-R14",status=status,productionApproval=False,changes=fixes,
                    sourceEvents=[dict(id=e["id"],actor=e["actor"],at=e["at"],action=e["action"],parent=e["parent"])
                                  for e in party["history"]],checkedFields=party["properties"],fullRecheck=True)

    @staticmethod
    def visible(role,log):
        if role=="R13":
            return log
        check(len(log)>=4)
        return [e for e in log if e["action"][-1] in ("A","B")]

    def view(self,role,log):
        visible = self.visible(role,log)
        return dict(events=visible,registry=self.current.summary if role=="R13" and len(log)>=3 else None,
                    parties={k:{f:v for f,v in p.items() if f in ("package","hashes","counts","archiveSha256")}
                             for k,p in self.current.parties.items()
                             if role=="R13" or any(e["action"]=="present"+k for e in log)})

    def read(self,role,data,log):
        visible = self.visible(role,log)
        if data["action"]=="download":
            check(set(data)=={"subject","action","sha256","name"})
            name = data["name"]
            if name in ("registry.zip","register.csv"):
                check(role=="R13" and len(log)>=3)
                blob = self.current.zip if name.endswith(".zip") else self.current.csv
            else:
                key, = [k for k,v in self.view(role,log)["parties"].items() if name==v["package"]+".zip"]
                blob = self.current.parties[key]["blob"]
            check(data["sha256"]==digest(blob))
            return dict(name=name,sha256=digest(blob),content=b64encode(blob).decode())
        if data["action"]=="exportHub":
            check(data=={"subject":self.subject,"action":"exportHub"} and role=="R13" and len(log)==len(self.steps))
            return dict(name="monthly.json",content=b64encode(encode(log[-1])).decode(),sha256=digest(encode(log[-1])))
        check(data["action"]=="report" and set(data)=={"subject","action","area"})
        area = data["area"]
        if area=="registry":
            check(role=="R13" and len(log)>=3)
            records = log[:3]
        else:
            check(area in ("A","B"))
            records = [e for e in visible if e["action"].endswith(area)]
            check(len(records)==3)
        return dict(subject=self.subject,events=records,actor=self.project+"-"+role,
                    result=records[-1]["proof"],training=True,operationalApproval=False)
