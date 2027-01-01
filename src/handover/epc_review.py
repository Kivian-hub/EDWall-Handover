"""Issuer-independent checks for a corrected, single-position training submission."""
from datetime import datetime
from .addressed import digest, document, is_digest
from .decisions import Assessment, Scope, evaluate_decision
from .intake import exact_text, require
from .readiness import Position
from .scoped import fingerprint


ROUTES = {"E18": ("R03", "E16"), "E19": ("R04", "E17"), "E24": ("R07", "E04")}
BINDING = ("projectCode", "objectId", "ds", "edition", "passportSha256", "tagsSha256")


def timestamp(value):
    require(exact_text(value), "INVALID_TIME", "event")
    at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(at.utcoffset() is not None, "INVALID_TIME", "event")
    return at


def by_key(items, key):
    require(isinstance(items, list) and all(isinstance(x, dict) and exact_text(x.get(key)) for x in items),
            "INVALID_RECORD", key)
    result = {x[key]: x for x in items}
    require(len(result) == len(items), "DUPLICATE_RECORD", key)
    return result


def read_passport(raw, anchor):
    require(digest(raw) == anchor["passportSha256"], "DIGEST_MISMATCH", "passport")
    packet = document(raw, "passport")
    body = packet["payload"].encode()
    require(packet["format"] == "edwall.handover.preview/1" and digest(body) == packet["sha256"],
            "INVALID_RECORD", "passport")
    data = document(body, "position")
    obj, origin = data["position"], data["origin"]
    require(data["project"] == anchor["projectCode"] and obj["objectId"] == anchor["objectId"]
            and obj["tag"] == anchor["tag"] and obj["package"] == anchor["ds"]
            and obj["package"].endswith("-02-A") and anchor["edition"] != "02"
            and data["installation"] == "match" and data["standardProjectId"] == anchor["projectId"],
            "SCOPE_MISMATCH", "DS")
    refs = origin["references"]
    require(refs["E11"]["revision"] == refs["E16"]["revision"] == "03"
            and refs["E17"]["revision"] == origin["snapshot"]["modelRevision"] == "V1"
            and origin["snapshot"]["elementId"] == obj["globalId"] and origin["snapshot"]["tag"] == obj["tag"]
            and all(refs[k]["projectId"] == anchor["projectId"] for k in ("E04", "E11", "E16", "E17")),
            "INPUT_MISMATCH", "E17")
    for key, field in (("E04", "standard"), ("E16", "audit"), ("E17", "model")):
        require(refs[key]["manifestSha256"] == data[field], "INPUT_MISMATCH", key)
    require(len(data["history"]) == 6 and data["history"][-1]["status"] == "accepted"
            and all(e["sourceSha256"] == anchor["tagsSha256"] and e["revision"] == "02"
                    and e["object"] == anchor["ds"] for e in data["history"]), "HISTORY_MISMATCH", "DS")
    require(set(by_key(data["values"], "slot")) == {f"A{i}" for i in range(1, 9)}, "INCOMPLETE_SET", "fields")
    return data


def verify_routes(anchor, rows, passport, at):
    entries = by_key(rows, "purpose")
    require(set(entries) <= ROUTES.keys(), "WRONG_TARGET", "routes")
    holds = []
    for name, (role, parent) in ROUTES.items():
        row, expected = entries.get(name), anchor["routes"][name]
        require(expected["currentSha256"] == passport["origin"]["references"][parent]["manifestSha256"]
                and expected["parentSha256"] != expected["currentSha256"], "INPUT_MISMATCH", name)
        if row is None:
            holds.append(name)
            continue
        require(set(row) == {"purpose", "actor", "at", "result", "reason", "requestSha256",
                             "parentSha256", "currentSha256"}
                and all(is_digest(row[k]) and row[k] == expected[k] for k in
                        ("requestSha256", "parentSha256", "currentSha256")), "INPUT_MISMATCH", name)
        require(row["actor"] == anchor["responders"][role] and exact_text(row["reason"])
                and timestamp(expected["notBefore"]) <= timestamp(row["at"]) <= at,
                "UNAUTHORIZED_RESPONSE", name)
        if row["result"] != "resolved":
            holds.append(name)
    return holds


def evaluate_grounds(anchor, raw, passport, at):
    """Evaluate only an operator-pinned scope. Even a positive result cannot publish anything."""
    report = document(raw, "grounds")
    require(set(report) == {*BINDING, "schema", "training", "routes", "relations", "criticalIssues"}
            and report["schema"] == "edwall.handover.grounds/1" and report["training"] is True
            and all(report[k] == anchor[k] for k in BINDING), "SCOPE_MISMATCH", "grounds")
    holds = verify_routes(anchor, report["routes"], passport, at)
    obj = (anchor["objectId"], passport["position"]["revision"])
    scope = Scope(anchor["ds"], anchor["edition"], digest(raw))
    assessments = []

    def add(group, key, state="met"):
        applicable = "unknown" if state == "unknown" else "required"
        assessments.append(Assessment(Position(key, group, applicable, state == "met",
                                               "" if state == "met" else str(key)), obj, state))
    for row in passport["values"]:
        add("attributes", row["slot"])
    for doc in sorted({(v["document"], v["edition"]) for v in passport["values"]}):
        add("documents", doc)
    add("modelLinks", passport["position"]["globalId"])
    for group, result in (("relations", "confirmed"), ("criticalIssues", "closed")):
        inventory = report[group]
        require(isinstance(inventory, dict) and set(inventory) == {"complete", "items"}
                and type(inventory["complete"]) is bool, "INVALID_INVENTORY", group)
        items = by_key(inventory["items"], "id")
        required = set(anchor[group])
        require(required and len(required) == len(anchor[group]) and items.keys() <= required,
                "SCOPE_MISMATCH", group)
        if group == "criticalIssues":
            require(anchor["projectCode"] + "-H001" in required, "INCOMPLETE_SET", group)
        if not inventory["complete"] or items.keys() != required:
            add(group, "inventory", "unknown")
        for key in sorted(required):
            item = items.get(key)
            valid = (item and set(item) == {"id", "result", "reason"} and item["result"] == result
                     and exact_text(item["reason"]))
            add(group, key, "met" if valid else "unmet")
    evaluation = evaluate_decision(assessments, "full", scope=scope, at=at, full_scope_access=True)
    holds.extend(str(x[1]) for x in sorted(evaluation.blockers))
    return dict(ready=not holds and evaluation.unconditional_full_export, blockers=holds,
                metrics={name: dict(numerator=m.numerator, denominator=m.denominator,
                                    missing=list(m.missing), unknown=list(m.unknown))
                         for name, m in evaluation.metrics.items()},
                scopeSha256=fingerprint(anchor), groundsSha256=digest(raw), releaseAllowed=False)


def commissioning(series, tag, system):
    """A successful repeat can close the defect in the exercise only."""
    steps = by_key(series, "code")
    require(set(steps) == {f"10.{n:02d}" for n in range(6, 13)}
            and all(r["tag"] == tag and r["system"] == system and is_digest(r["sha256"])
                    for r in steps.values()), "INCOMPLETE_SET", "commissioning")

    def field(n, name):
        return steps[f"10.{n:02d}"]["fields"].get(name)

    require(field(6, "Случай") == field(9, "Случай") == "DEF-10"
            and field(7, "Протокол") == field(9, "Предыдущий протокол") == "PT-10"
            and field(7, "По заданию") == field(8, "Новая отметка") == "XT1.01"
            and field(8, "Прежняя отметка") == "XT1.10" and "XT1.10" in str(field(7, "Обнаружено"))
            and field(8, "Статус") == "Предъявлено" and "XT1.01" in str(field(9, "Проверено"))
            and str(field(9, "Повторный результат")).startswith("Положительный")
            and field(10, "Система") == system and field(10, "Протокол основания") == "PT-10-R"
            and field(11, "Индивидуальный этап") == "PT-10-R" and field(11, "Комплексный этап") == "CT-10"
            and field(12, "Включены") == "PT-10, DEF-10, ответ, PT-10-R, CT-10"
            and field(12, "Первичная проверка") == "Замечание", "INVALID_TRANSITION", "commissioning")
    return dict(system=system, initial="PT-10", initialPassed=False, defect="DEF-10", repeat="PT-10-R",
                replyIsClosure=False, repeatPassed=True, integrated="CT-10", startAuthorized=False,
                technicalAcceptance=False, evidence=series)


def check_asset(rows, project, object_id):
    assets = by_key(rows, "row")
    key = project + "-S001"
    require(key in assets and assets[key]["objectId"] == object_id
            and assets[key]["source"] == project + "-A001" and assets[key]["target"] == project + "-A001-R"
            and all(r["row"].startswith(project + "-") and r["objectId"].startswith(project + "-")
                    and type(r["eligible"]) is bool and (not r["eligible"] or r["source"] == r["target"])
                    for r in rows) and assets[key]["eligible"] is False, "INPUT_MISMATCH", "EAM")
    return dict(conflict=assets[key], eligible=[r for r in rows if r["eligible"]], imported=False,
                operationalTransfer=False)

