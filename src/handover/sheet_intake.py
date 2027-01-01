"""Verify the Audit references against the actual issued DS, registry and supply."""
from base64 import b64decode
from .addressed import digest, document
from .epc_review import by_key, timestamp
from .epc_workflow import require_access as check
from .followup import encode
from .supply_audited import audit_acceptance_error
from .supply_ds import read_table


def verify_references(current, raw, accepted):
    site=current.code
    pkg=document(raw,"reference package")
    reply=document(accepted,"supply")
    supply=reply["decisions.json"]
    check(not audit_acceptance_error(site,supply,reply["supply.json"]))
    report=pkg["report.json"]
    events=pkg["events.json"]
    by_id=by_key(events,"id")
    release=current.gate["history"][-1]
    check(report["schema"]=="edwall.audit.sheet-links/1" and report["training"] is True
          and report["customerDecision"] is None and report["project"]==site and report["registry"]==current.ref
          and report["revision"]==current.revision and report["registryRelease"]==release["id"]
          and report["registrySha256"]==digest(encode(release))
          and report["supplyRelease"]==supply["history"][-1]["id"]
          and report["supplySha256"]==supply["supplySha256"] and report["eventsSha256"]==digest(encode(events))
          and report["release"]==events[-2] and report["receipt"]==events[-1])
    for (step,role),e in zip([("match_A","R03"),("review","R02"),("approve","R05"),
                              ("release","R05"),("receive","R13")],events[-5:],strict=True):
        prior=by_id[e["parent"]]
        check(e["action"]==step and e["actor"]==site+"-"+role and e["project"]==site
              and e["evidence"]==prior["evidence"] and timestamp(e["at"])>=timestamp(prior["at"]))
    rows=by_key(supply["rows"],"row")
    amended=current.scopes["registry"].json("History/evidence")
    receipts={key:v["receipt"] for key,v in amended.items() if v["receipt"]}
    check(receipts=={x["id"]:report["supplyRelease"] for x in supply["criticalIssues"]})
    check(set(rows)==report["decisions"].keys() and len(rows)==48)
    evidence=current.scopes["registry"].json("proof")
    check(len(report["links"])==report["count"]==len(rows)*3)
    check(len(by_key(report["links"],"id"))==report["count"])
    for key,filename,pin,count in (("links","sheets.csv","sheetSha256","changed"),
                                   ("dependencies","contractor.csv","contractorSha256","contractorChanged")):
        csv=b64decode(pkg[filename],validate=True)
        check(digest(csv)==report[pin] and len(read_table(csv))==len(report[key])
              and sum(x["moved"] for x in report[key])==report[count])
        for item in report[key]:
            row=rows[item["row"]]
            step=by_id[report["decisions"][item["row"]]]
            old,new=item["original"],item["current"]
            check(item["objectId"]==row["objectId"] and item["tag"]==row["tag"]
                  and step["target"]==item["row"] and step["actor"]==site+"-R02" and step["status"]=="verified"
                  and old["document"]==new["document"] and item["moved"] is (old["page"]!=new["page"])
                  and [new["file"],new["page"]] in evidence[row["objectId"]].values()
                  and new["sha256"]==current.inputs[new["file"]])
            if key=="links":
                check(any(x["file"]==item["source"] and x["sha256"]==item["sourceSha256"] and
                          x["kind"]==item["kind"] for x in row["documents"]))
            if item["moved"]:
                check(step["action"]=="recheck")
                side,actor={"passport":("vendor",item["author"]),"asBuilt":("site",item["inspector"]),
                            "contractor":("A",site+"-R11-A")}[item["kind"]]
                replies=[x for x in events if x["target"]==item["row"] and x["action"]=="reply_"+side]
                check(len(replies)==1)
                reply=replies[0]
                received=by_id[reply["parent"]]
                check(reply["actor"]==received["actor"]==actor and received["action"]=="get_"+side
                      and reply["revision"]=="01" and reply["amendment"]==received["requested"]
                      and timestamp(received["at"])<=timestamp(reply["at"])<=timestamp(step["at"])
                      and any(x["original"]==old and x["current"]==new and x["id"]==item["id"] for x in reply["amendment"]))
    approvals=current.scopes["B"].json("decisions")["history"][1]["resolutions"]
    check(len(approvals)==1)
    td=approvals[0]
    asset=rows[td["row"]]
    check(td["id"]==site+"-TD03" and td["release"]==report["supplyRelease"]
          and asset["history"]["events"]["vendor"]==td["vendor"]
          and td["objectId"]==asset["objectId"] and td["equipment"]==asset["equipment"]
          and td["value"]==asset["serial"]==current.units[td["objectId"]]["A3"]
          and asset["documentSha256"]==td["sha256"])
    return dict(count=report["count"],changed=report["changed"],contractor=report["contractorChanged"],
                actor=report["receipt"]["actor"],release=report["release"]["id"],source=digest(raw),audit=digest(accepted))
