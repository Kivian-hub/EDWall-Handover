# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Pinned, synthetic attribute inspection for addressed E04 and E11.

This module consumes previously inspected packages. The policy is installed by
the recipient, never selected by the submitter. It cannot issue a customer decision.
"""
from collections import defaultdict
from decimal import Decimal
import re

from .validation import DECIMAL, digest, limit, parse, require, utc
from .assurance import Asset, AssetIndex, Evidence
from .projection import ID, _match, _shape, _text
from .standard import inspect_standard

PAYLOAD = "data/payload.json"
SOURCE = "data/source.json"
PROOF = "data/inspection.json"
POLICY = "edwall.inspection.v1"
REPORT = "edwall.inspection.result.v1"
ASSET_FIELDS = {"objectId", "classId", "site", "position", "instance", "sourceCode", "aliases", "revision"}
RULE_FIELDS = {"id", "classId", "propertyId", "state", "kind", "minimum", "maximum", "unit",
               "low", "high", "length", "source", "codes", "losses", "criticality", "evidence"}
FACT_FIELDS = {"objectId", "classId", "propertyId", "raw", "value", "unit"}
SOURCE_FIELDS = FACT_FIELDS | {"source", "documentId", "documentRevision", "evidence", "author",
                               "observedAt", "site", "position", "instance", "revision", "sourceCode"}


def _identity(value):
    # AssetIndex preserves every character and rejects embedded terminators.
    return _text(value) and "\0" not in value


def read_policy(raw):
    limit(len(raw), 2 * 1024 * 1024, "inspection.policy")
    policy = parse(raw)
    _shape(policy, {"schema", "manifestSha256", "projectId", "scope", "stageId", "revision",
                    "organization", "assets", "rules"}, "inspection.policy")
    require(policy["schema"] == POLICY, "inspection.schema", POLICY, "UNSUPPORTED_SCHEMA")
    for key in ("manifestSha256", "projectId", "scope", "stageId", "revision", "organization"):
        require(_identity(policy[key]), "inspection." + key)
    for key in ("assets", "rules"):
        require(type(policy[key]) is list and 0 < len(policy[key]) <= 2000, "inspection." + key)
    ids = set()
    for item in policy["assets"]:
        _shape(item, ASSET_FIELDS, "inspection.asset")
        require(all(_identity(item[k]) for k in ASSET_FIELDS - {"aliases"})
                and _match(item["objectId"], ID) and _match(item["classId"], ID)
                and type(item["aliases"]) is list and all(_identity(a) for a in item["aliases"])
                and item["objectId"] not in ids, "inspection.asset", "unique object in this publication")
        ids.add(item["objectId"])
    rules = set()
    for row in policy["rules"]:
        _shape(row, RULE_FIELDS, "inspection.rule")
        require(_text(row["id"]) and row["id"] not in rules and type(row["minimum"]) is int
                and _match(row["propertyId"], ID) and _match(row["classId"], ID)
                and row["criticality"] in ("blocking", "advisory")
                and (row["state"] != "required" or row["criticality"] == "blocking")
                and row["evidence"] in ("dataSheet", "register", "certificate")
                and type(row["losses"]) is list and all(_text(x) for x in row["losses"]),
                "inspection.rule", "unique rule with explicit policy")
        rules.add(row["id"])
    return policy


def _published_evidence(model, parents, cell, rule):
    """Bind the addressed rule to its nearest published owner, including inherited cells."""
    name = "inspection.rule.evidence"
    owner = cell["class_id"]
    suffix = "/" + cell["attribute_id"] + "/" + cell["stage_id"]
    details = parse(cell["format"].encode()) if cell["format"] is not None else {}
    require(isinstance(details, dict) and cell["id"] == owner + suffix, name, "exact publication cell")
    seen = set()
    decisions = model["requirements"]
    while owner + suffix not in decisions:
        require(model.get("basis", {}).get("propagate") is True and owner in parents and owner not in seen,
                name, "published requirement owner", "DIGEST_MISMATCH")
        seen.add(owner)
        owner = parents[owner]
    inherited = owner if owner != cell["class_id"] else None
    decision = decisions[owner + suffix]
    require(details.get("inherited") == inherited and type(decision) is dict
            and decision.get("state") == cell["state"], name, "effective decision and state", "DIGEST_MISMATCH")
    if "evidencePolicy" not in decision:
        # Previous publications rely solely on the separately installed recipient policy.
        return
    expected = {key: rule[key] for key in ("evidence", "criticality")}
    require(cell["state"] in ("required", "optional") and decision["evidencePolicy"] == expected,
            name, "published evidence type and criticality", "DIGEST_MISMATCH")


def verify_rules(policy, standard_files):
    require(standard_files.keys() == {PAYLOAD, "data/native.zip"}, "inspection.standard", "exact native publication")
    data = parse(standard_files[PAYLOAD])
    _shape(data, {"recipient", "stageId", "sourcePackageId", "nativeVersion", "format", "publicationSha256",
                  "classes", "documents", "relations", "geometry", "completeness"}, "inspection.standard")
    classes = {a["classId"] for a in policy["assets"]}
    require(policy["stageId"] == data.get("stageId") and data.get("format") == "csv"
            and data["recipient"] == "Handover" and data["nativeVersion"] == "1.1.0"
            and data["documents"] == [] and data["relations"] == []
            and len(data["classes"]) == len(classes)
            and {r["classId"] for r in data["classes"] if r["role"] in ("equipment", "tag")} == classes,
            "inspection.scope", "exact addressed stage and classes", "SCOPE_MISMATCH")
    require(len(data["geometry"]) == len(classes)
            and {r["classId"] for r in data["geometry"] if r["state"] in ("required", "notApplicable")
                 and _text(r["reason"])} == classes, "inspection.geometry", "every class explicitly scoped")
    category_states = dict(data="required", documents="notApplicable", relations="notApplicable",
                           geometry="required" if any(r["state"] == "required" for r in data["geometry"])
                           else "notApplicable", criticalFindings="notApplicable")
    require(len(data["completeness"]) == len(category_states) and
            {r["category"]: r["state"] for r in data["completeness"] if _text(r["reason"])} == category_states,
            "inspection.completeness", "explicit supported scope", "SCOPE_MISMATCH")
    native = inspect_standard(standard_files["data/native.zip"], "csv", expected_version="1.1.0",
                              expected_project=policy["projectId"])
    tables = native.tables
    require(not any(row["class_id"] in classes and row["stage_id"] == policy["stageId"]
                    for row in tables["DocumentRequirements"])
            and not any({row["from_id"], row["to_id"]} <= classes for row in tables["Relations"]),
            "inspection.scope", "no uninspected links or document requirements", "SCOPE_MISMATCH")
    cells = {r["id"]: r for r in tables["Requirements"]
             if r["stage_id"] == policy["stageId"] and r["class_id"] in classes}
    require(cells.keys() == {r["id"] for r in policy["rules"]}
            and classes == {c["class_id"] for c in cells.values()}, "inspection.rules", "every published cell")
    attrs = {r["id"]: r for r in tables["Attributes"]}
    codes = defaultdict(list)
    for row in tables["ListValues"]:
        codes[row["list_id"]].append(row["code"])
    snapshot = parse("".join(row["payload"] for row in sorted(tables["StandardSnapshot"],
                                                              key=lambda r: r["position"])).encode())
    model = parse(snapshot["standard"].encode())
    require(isinstance(model, dict) and isinstance(model.get("requirements"), dict)
            and all(isinstance(model.get(k, {}), dict) for k in ("basis", "bindings", "definitions")),
            "inspection.snapshot")
    links = snapshot["catalog"].get("parents", [])
    require(type(links) is list and all(type(pair) is list and len(pair) == 2 and all(map(_text, pair))
                                      for pair in links), "inspection.snapshot.parents")
    parents = dict(links)
    require(len(parents) == len(links), "inspection.snapshot.parents", "one parent per class")
    reasons = {r["target_id"]: r["reason"] for r in tables["Overrides"]
               if r["target_table"] == "Requirements" and r["field"] == "state"}
    for rule in policy["rules"]:
        cell = cells[rule["id"]]
        _published_evidence(model, parents, cell, rule)
        prop, obj = cell["attribute_id"], cell["class_id"]
        attr = attrs[prop]
        fmt = parse(attr["format"].encode())
        require(type(fmt) is dict and all(rule[k] == v for k, v in {
            "propertyId": prop, "classId": obj, "state": cell["state"], "kind": fmt.get("kind"),
            "source": cell["data_source"], "low": attr["minimum"], "high": attr["maximum"],
            "unit": attr["unit_id"], "length": attr["length"], "codes": sorted(codes[prop])
        }.items()), "inspection.rule", "exact published constraint", "DIGEST_MISMATCH")
        # A receiver may not erase a loss reported at export. The v1 wire carries
        # one occurrence and no arbitrary expression or class binding evaluator.
        definitions = model.get("definitions", {})
        if (any(key in definitions for key in ("attribute/" + prop, "property/" + obj + "/" + prop))
                or obj + "/" + prop in model.get("bindings", {}) or model.get("basis", {}).get("propagate")
                and (definitions or model.get("bindings"))):
            require(bool(rule["losses"]), "inspection.rule.losses", "explicit unsupported constraint")
        rule["reason"] = reasons.get(cell["id"], "")
        rule["propertyName"] = attr["name"]
    return data


def value_error(rule, value, unit):
    if not _text(value):
        return "missing"
    if unit != rule["unit"]:
        return "unit"
    if rule["length"] is not None and len(value) != rule["length"]:
        return "length"
    kind = rule["kind"]
    if kind == "decimal":
        if len(value) > 256 or not re.fullmatch(DECIMAL, value):
            return "decimal"
        if (rule["low"] is not None and Decimal(value) < Decimal(rule["low"])
                or rule["high"] is not None and Decimal(value) > Decimal(rule["high"])):
            return "range"
    elif kind == "list" and value not in rule["codes"]:
        return "code"
    elif kind == "asciiDigits" and not re.fullmatch("[0-9]+", value):
        return "digits"
    elif kind not in ("text", "list", "asciiDigits"):
        return "unsupported"
    return ""


def read_facts(files, assets, declared):
    require(files.keys() == {PAYLOAD, SOURCE}, "inspection.files", "observations and exact source")
    payload, source = parse(files[PAYLOAD]), parse(files[SOURCE])
    rows = payload["observations"]
    require(type(source) is list and len(source) == len(rows) <= 2000, "inspection.source", "all source rows")
    fingerprint = digest(files[SOURCE])
    seen, revisions, facts = set(), set(), defaultdict(list)
    for index, row in enumerate(rows):
        at = f"inspection.observations[{index}]"
        _shape(row, FACT_FIELDS | {"evidence", "status"}, at)
        proof = row["evidence"]
        _shape(proof, {"fileSha256", "locator"}, at + ".evidence")
        match = re.fullmatch(r"data/source\.json#/(0|[1-9][0-9]{0,3})", proof["locator"]) if _text(proof["locator"]) else None
        require(match and proof["fileSha256"] == fingerprint, at + ".evidence", "exact source", "DIGEST_MISMATCH")
        pos = int(match[1])
        require(pos < len(source) and pos not in seen, at + ".locator", "unique source row")
        seen.add(pos)
        original = source[pos]
        _shape(original, SOURCE_FIELDS, at + ".source")
        require(all(_text(original[k]) for k in SOURCE_FIELDS - {"unit", "raw", "value"})
                and isinstance(original["value"], str) and isinstance(original["raw"], str)
                and (original["unit"] is None or _text(original["unit"]))
                and all(original[k] == row[k] for k in FACT_FIELDS), at + ".source", "exact fact", "DIGEST_MISMATCH")
        utc(original["observedAt"], at + ".observedAt")
        obj = assets.get(row["objectId"])
        require(obj and all(original[k] == obj[k] for k in ("site", "instance", "position", "revision",
                                                            "sourceCode", "classId"))
                and (row["classId"], row["propertyId"]) in declared, at, "declared asset and field", "SCOPE_MISMATCH")
        revisions.add((original["documentId"], original["documentRevision"]))
        facts[row["objectId"], row["propertyId"]].append((index, row, original))
    require(payload["sourceRevisions"] == [dict(documentId=d, revision=r) for d, r in sorted(revisions)],
            "inspection.sourceRevisions", "exact ordered document revisions")
    return facts


def asset_index(policy):
    """Read a verified policy or saved inspection report without rewriting its source."""
    return AssetIndex(Asset(policy["organization"], policy["projectId"], row["site"], row["objectId"],
                            row["position"], row["instance"], row["revision"], row["sourceCode"],
                            tuple(row["aliases"])) for row in policy["assets"])


def inspect_facts(raw, standard, standard_files, observations, files, *, scope):
    """Inspect already validated E04/E11 bytes. All expected objects come from policy."""
    policy = read_policy(raw)
    require(standard.purpose == "E04" and observations.purpose == "E11" and not standard.inputs
            and observations.inputs == (standard.reference,) and standard.synthetic and observations.synthetic
            and not standard.partial and not observations.partial and standard.project_id == observations.project_id
            == policy["projectId"] and standard.revision == policy["revision"] and policy["scope"] == scope
            and policy["manifestSha256"] == standard.manifest_sha256,
            "inspection.inputs", "exact synthetic E04 and E11", "DIGEST_MISMATCH")
    data = verify_rules(policy, standard_files)
    assets = {a["objectId"]: a for a in policy["assets"]}
    identities = asset_index(policy)
    groups = defaultdict(list)
    for rule in policy["rules"]:
        groups[rule["classId"]].append(rule)
    limit(sum(len(groups[a["classId"]]) for a in assets.values()), 10000, "inspection.positions")
    facts = read_facts(files, assets, {(r["classId"], r["propertyId"]) for r in policy["rules"]})
    checks, selected, issues = [], [], []
    for uid, asset in assets.items():
        key = (policy["organization"], policy["projectId"], asset["site"], uid, asset["position"],
               asset["instance"], asset["revision"])
        identity = identities.exact(key, asset["sourceCode"])
        if not any(r["state"] == "required" for r in groups[asset["classId"]]):
            issues.append(dict(objectId=uid, code="no-required-rule"))
        for rule in groups[asset["classId"]]:
            state = rule["state"]
            entries = facts[uid, rule["propertyId"]]
            result = dict(objectId=uid, ruleId=rule["id"], propertyId=rule["propertyId"], propertyName=rule["propertyName"],
                          applicability=state, reason=rule["reason"], criticality=rule["criticality"],
                          source=rule["source"], evidence=rule["evidence"], indices=[r[0] for r in entries])
            error = ""
            if state not in ("required", "optional", "notApplicable"):
                error = "unknown"
            elif rule["losses"] or rule["maximum"] != "1" or rule["minimum"] != int(state == "required"):
                error = "unsupported"
            elif state == "notApplicable":
                if entries or not _text(rule["reason"]):
                    error = "exclusion"
            elif not _text(rule["source"]):
                error = "source"
            elif not entries:
                if state == "required":
                    error = "missing"
            elif len(entries) != 1:
                error = "conflict"
            else:
                index, row, original = entries[0]
                if row["status"] != "checked":
                    error = "unchecked"
                elif original["source"] != rule["source"] or original["evidence"] != rule["evidence"]:
                    error = "source"
                else:
                    error = value_error(rule, row["value"], row["unit"])
                result.update(locator=row["evidence"]["locator"], documentId=original["documentId"],
                              value=row["value"], unit=row["unit"], original=row["raw"],
                              documentRevision=original["documentRevision"], author=original["author"],
                              observedAt=original["observedAt"])
                if not error:
                    Evidence(identity, scope, rule["id"], "rule", "required", "passed", row["value"],
                             result["locator"], original["author"], original["observedAt"])
                    selected.append(index)
            if error:
                issues.append(dict(objectId=uid, ruleId=rule["id"], code=error))
            result["outcome"] = error or ("excluded" if state == "notApplicable" else
                                           "passed" if entries else "optional-empty")
            checks.append(result)
    return dict(schema=REPORT, policySha256=digest(raw), standardSha256=standard.manifest_sha256,
                observationsSha256=observations.manifest_sha256, scope=scope, organization=policy["organization"],
                projectId=policy["projectId"], stageId=policy["stageId"], assets=policy["assets"],
                checks=checks, geometry=data["geometry"], issues=issues, selected=sorted(selected),
                eligible=not issues and bool(selected))
