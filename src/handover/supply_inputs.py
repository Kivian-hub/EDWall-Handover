"""Adapt the Contracts training transfer without modifying its evidence."""
from .epc_review import by_key, timestamp
from .intake import require
from .supply import exact_members, DOCUMENTS, COLUMNS, HEADING


def transfer_rows(base, issued, transfer, inspections, resolution, eam, supply_sha256):
    code = base["project"]
    origin = base["sourceSha256"]
    require(transfer["rows"] == issued and transfer["project"] == inspections["project"] == code
            and transfer["training"] is inspections["training"] is True
            and transfer["edition"] == inspections["edition"] == "02"
            and transfer["supplySha256"] == supply_sha256 and transfer["sourceSha256"] == origin
            and transfer["resolution"] == resolution, "SCOPE_MISMATCH", "transfer")
    require(resolution["project"] == code and resolution["row"] == code+"-S001"
            and resolution["objectId"] == base["anchors"][0]["identity"]["tagId"]
            and resolution["serial"] == base["anchors"][0]["identity"]["serial"]
            and resolution["role"] == "R15" and resolution["actor"] == code+"-R15"
            and resolution["training"] is True and not resolution["productionApproval"]
            and resolution["sourceSha256"] == origin and resolution["accepted"] == code+"-A001"
            and resolution["rejected"] == resolution["prior"]["Актив"]["seen"] == code+"-A001-R",
            "MISSING_APPROVAL_EVIDENCE", "S001")
    require(resolution["prior"]["Актив"]["active"] == resolution["accepted"] and resolution["status"] == "corrected"
            and resolution["caseId"] == code+"-CT17-S001-EAM", "HISTORY_MISMATCH", "S001")
    current = by_key(transfer["eam"], "rowId")
    inspected = by_key(inspections["rows"], "rowId")
    records = by_key(eam, "Строка")
    require(len(current) == len(inspected) == len(records) == 48, "INCOMPLETE_SET", "Supply")
    items, assets = [], []
    for row in issued:
        key = row["rowId"]
        i = inspected[key]
        decision = i["decision"]
        require(row["projectCode"] == i["project"] == code and row["training"] is i["training"] is True
                and row["revision"] == i["revision"] == "02" and row["sourceSha256"] == origin
                and row["received02"] <= row["checked02"] <= row["accepted02"]
                and i["modelSha256"] == base["modelSha256"] and i["element"] == row["elementId"]
                and i["confirmed"] is row["asBuiltConfirmed"] is row["confirmed"] is True
                and i["documentSha256"] == row["asBuiltSha256"] and i["document"] == row["asBuilt"]
                and all(i[k] == row[k] for k in ("rowId", "tagId", "tag", "equipment", "serial", "globalId"))
                and i["projectXYZ"] == i["confirmationXYZ"] == row["xyz"]
                and decision == row["approval"] and decision["id"] == row["asBuiltDecision"]
                and decision["sourceSha256"] == origin and decision["training"] is True
                and decision["role"] == "R06" and decision["discipline"] == row["discipline"]
                and decision["actor"] == code+"-R06"+("" if row["discipline"] == "ME" else "-"+row["discipline"])
                and i["confirmedBy"] == code+"-R12"+("" if row["module"] == "M01" else "-"+row["module"])
                and row["inspector"] == i["confirmedBy"]
                and i["inspectionDate"] <= decision["time"][:10]
                and timestamp(decision["time"]) <= timestamp(i["confirmedAt"]),
                "MISSING_APPROVAL_EVIDENCE", key)
        docs = {}
        for kind in DOCUMENTS:
            prefix = f'Supply/{row["supplier"]}/{key.split("-")[-1]}/'
            require(row[kind].startswith(prefix) and row[kind].endswith("_R02.pdf"),
                    "WRONG_TARGET", kind)
            docs[kind] = dict(rowId=key, tagId=row["tagId"], page=1, sha256=row[kind+"Sha256"])
        inspection = {k: i[k] for k in ("confirmedBy", "confirmedAt", "inspectionDate", "confirmationXYZ",
                                         "globalId", "element", "decision", "syntheticInspection")}
        selected = dict(row, system=row["subsystem"], systemCode=row["system"], docs=docs,
                        corrections=row["history"], inspection=inspection)
        asset = current[key]
        require(asset["project"] == code and asset["objectId"] == row["tagId"]
                and asset["sourceSha256"] == origin and asset["owner"] == row["owner"],
                "INPUT_MISMATCH", "asset")
        normalized = dict(asset, eq=asset["equipment"], system=asset["subsystem"])
        require(all(str(normalized[k]) == str(selected[k]) == records[key][f]
                    for k, f in zip(COLUMNS, HEADING)), "INPUT_MISMATCH", key)
        assets.append({k: normalized[k] for k in COLUMNS})
        items.append(selected)
    return exact_members(code, items, base["anchors"]), assets
