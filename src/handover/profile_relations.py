"""Count directed relation obligations from the approved project profile."""

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json

from .intake import exact_text, unique_members
from .readiness import Position


ObjectKey = tuple[str, str]


@dataclass(frozen=True)
class ScopedObject:
    key: ObjectKey
    class_id: str
    role: str


@dataclass(frozen=True)
class AssessedLink:
    source: ObjectKey
    target: ObjectKey
    type_id: str
    scope_id: str
    revision: str
    confirmed: bool
    evidence_id: str


def matches(row, rule, prefix):
    role = rule.get(prefix + "Role")
    class_id = rule.get(prefix + "ClassId")
    return (role is None or role == row.role) and (class_id is None or class_id == row.class_id)


def applicability(policy):
    state, basis = policy.get("state"), policy.get("basisRef")
    if state == "applicable":
        return "required", basis or ""
    if state == "not-applicable" and exact_text(basis):
        return "not-applicable", basis
    return "unknown", basis or ""


def expected_pairs(ref, expected_sets, context, rule_id, *, addressed):
    if not isinstance(ref, dict) or not all(exact_text(ref.get(field)) for field in ("id", "version", "sha256")):
        raise ValueError(f"Missing expected-pair list pin for {rule_id}.")
    key = ref["id"], ref["version"]
    raw = expected_sets.get(key)
    if type(raw) is not bytes or sha256(raw).hexdigest() != ref["sha256"]:
        raise ValueError(f"Wrong expected-pair list digest for {rule_id}.")
    document = json.loads(raw, object_pairs_hook=unique_members)
    bound_scope = {field: context[field] for field in ("projectId", "scopeId")} if addressed else context
    if any(document.get(field) != value for field, value in (
        ("id", key[0]), ("version", key[1]), ("ruleId", rule_id), *bound_scope.items(),
    )):
        raise ValueError(f"Wrong expected-pair list scope for {rule_id}.")
    seen = set()
    for row in document["pairs"]:
        source_parts = [row["sourceId"], row["sourceRevision"]] if addressed else row["source"]
        target_parts = [row["targetId"], row["targetRevision"]] if addressed else row["target"]
        if any(type(endpoint) is not list or len(endpoint) != 2
               or not all(exact_text(part) for part in endpoint)
               for endpoint in (source_parts, target_parts)):
            raise ValueError(f"Invalid expected pair in {rule_id}.")
        source, target = tuple(source_parts), tuple(target_parts)
        if (source, target) in seen:
            raise ValueError(f"Duplicate expected pair in {rule_id}.")
        seen.add((source, target))
        yield source, target, ({"state": "applicable", "basisRef": ref["sha256"]} if addressed
                               else row.get("applicability", {}))


def relation_positions(rules, objects, links, expected_sets, context, e16_revision, *, addressed=False):
    """Yield mandatory readiness positions and retain their applicability basis."""
    by_key = {row.key: row for row in objects}
    if len(by_key) != len(objects):
        raise ValueError("Duplicate object and revision in the assessment scope.")
    confirmed = defaultdict(set)
    for link in links:
        if (link.confirmed is True and link.revision == e16_revision
                and link.scope_id == context["scopeId"] and exact_text(link.evidence_id)
                and link.source in by_key and link.target in by_key):
            confirmed[link.source, link.type_id].add(link.target)

    seen_rules = set()
    for rule in rules:
        rule_id = rule["id"]
        if not exact_text(rule_id) or rule_id in seen_rules:
            raise ValueError("Missing or duplicate relation rule ID.")
        seen_rules.add(rule_id)
        if rule.get("mandatory") is False:
            continue
        state, reason = applicability(rule.get("applicability", {}))
        if (rule.get("mandatory") is not True or not exact_text(rule.get("requirementRef"))
                or rule.get("constraints")):
            state = "unknown"
        if state != "required":
            yield Position((rule_id, "rule"), "relations", state, False, reason)
            continue
        if rule.get("direction") != "source-to-target" or not exact_text(rule.get("typeId")):
            raise ValueError(f"Missing or unsupported direction or type for {rule_id}.")
        # Validate both selectors even if no objects were found in the scope.
        for prefix in ("source", "target"):
            if not any(exact_text(rule.get(prefix + suffix)) for suffix in ("Role", "ClassId")):
                raise ValueError(f"Missing {prefix} selector for {rule_id}.")

        sources = {key for key, row in by_key.items() if matches(row, rule, "source")}
        targets = {key for key, row in by_key.items() if matches(row, rule, "target")}
        mode = rule["counting"]["mode"]
        if mode == "per-source-object":
            minimum = rule["counting"]["minimumConfirmed"]
            if type(minimum) is not int or minimum < 1:
                raise ValueError(f"Invalid minimum confirmed count for {rule_id}.")
            for source in sorted(sources):
                met = len(confirmed[source, rule["typeId"]] & targets) >= minimum
                yield Position((rule_id, json.dumps(source)), "relations", "required", met, reason)
        elif mode == "per-expected-link":
            pin = rule["counting"].get("expectedSetRef")
            if addressed and (pin is None or (pin["id"], pin["version"]) not in expected_sets):
                yield Position((rule_id, "expected-list"), "relations", "unknown", False,
                               "Approved expected list unavailable")
                continue
            for source, target, policy in expected_pairs(pin, expected_sets, context, rule_id, addressed=addressed):
                pair_state, pair_reason = applicability(policy)
                met = source in sources and target in targets and target in confirmed[source, rule["typeId"]]
                yield Position((rule_id, json.dumps((source, target))), "relations", pair_state, met, pair_reason)
        else:
            raise ValueError(f"Unsupported relation counting mode for {rule_id}.")
