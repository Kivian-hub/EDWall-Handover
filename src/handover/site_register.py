"""Site inspections and handover readiness are separate from the 3D model match."""
from .intake import exact_text, require
from .passport_register import day


def assess_site(record, as_of):
    cutoff = day(as_of)

    def known(stamp):
        return stamp is not None and day(stamp) <= cutoff

    require(all(exact_text(record.get(k)) for k in ("project", "id", "objectId", "tag", "equipment", "scope"))
            and record["design"][0] == record["tag"] and len(record["design"]) == 4
            and set(record["obligations"]) == {"PS", "OP", "EX"}, "INVALID_RECORD", "site")
    inspected = known(record["inspected"])
    actual = record["actual"] if inspected else None
    deviation = inspected and actual != record["design"]
    confirmed = known(record["confirmed"])
    if confirmed:
        require(inspected and record["inspected"] <= record["confirmed"] and
                (not deviation or known(record["resolved"]) and
                 record["inspected"] <= record["resolved"] <= record["confirmed"]),
                "MISSING_APPROVAL_EVIDENCE", record["id"])
    state = "confirmed" if confirmed else "deviation" if deviation else "pending"
    missing = [k for k, stamp in record["obligations"].items() if not known(stamp)]
    if not confirmed:
        missing.append("installation-unconfirmed")
    asset, row = record["asset"], record["eam"]
    require(len(asset) == 10 and all(exact_text(key) for key in asset), "INVALID_RECORD", record["id"])
    errors = ["missing-row"] if row is None else [
        k for k, v in asset.items() if not exact_text(v) or row.get(k) != v]
    if row and set(row) - set(asset):
        errors.append("unknown-field")
    return {**{k: record[k] for k in ("project", "id", "objectId", "tag", "equipment", "scope", "design")},
            "asOf": as_of, "state": state, "actual": actual, "deviation": deviation,
            "inspected": record["inspected"] if inspected else None,
            "confirmed": record["confirmed"] if confirmed else None,
            "ready": not missing, "missing": missing, "eligible": not (missing or errors),
            "eamDifferences": errors}


def site_register(records, expected_ids, *, project, as_of):
    rows = [assess_site(r, as_of) for r in records]
    require(rows and all(r["project"] == project for r in rows)
            and len(rows) == len(set(expected_ids)) == len(expected_ids)
            and {r["id"] for r in rows} == set(expected_ids), "INCOMPLETE_SET", "site")
    groups = {s: all(r["ready"] for r in rows if r["scope"] == s) for s in sorted({r["scope"] for r in rows})}
    return dict(rows=rows, counts=[sum(r[k] for r in rows) for k in ("ready", "eligible")], subsystems=groups,
                deviations=[r["id"] for r in rows if r["deviation"]],
                uninspected=[r["id"] for r in rows if not r["inspected"]])

