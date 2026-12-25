"""Evaluate a pinned local profile and capture the input and output of the assessment."""

from base64 import b64encode
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
import json

from .decisions import require_aware
from .intake import InputReference, NativePublicationReference, exact_text, reference_data, unique_members
from .profile_relations import AssessedLink, ScopedObject, relation_positions
from .readiness import Position, calculate_readiness


ALGORITHM_VERSION = "handover-profile-readiness/1.1.0"
CATEGORIES = {"data": "attributes", "documents": "documents", "relations": "relations",
              "geometry": "modelLinks", "critical-findings": "criticalIssues"}


@dataclass(frozen=True)
class ProfilePin:
    id: str
    version: str
    sha256: str


@dataclass(frozen=True)
class AssessmentScope:
    project_id: str
    stage: str
    recipient_id: str
    scope_id: str

    def fields(self):
        return dict(projectId=self.project_id, stage=self.stage, recipientId=self.recipient_id,
                    scopeId=self.scope_id)


def assess_and_freeze(raw_profile: bytes, *, pin: ProfilePin, scope: AssessmentScope,
                      publications: tuple[InputReference, ...], at: datetime,
                      objects: tuple[ScopedObject, ...], links: tuple[AssessedLink, ...],
                      positions: tuple[Position, ...], expected_sets: dict[tuple[str, str], bytes],
                      full_scope_access: bool, native_publication: NativePublicationReference | None = None) -> bytes:
    """Return the baseline record as immutable bytes using an authorized profile pin."""
    if full_scope_access is not True:
        raise PermissionError("Full scope access is required to assess a profile.")
    require_aware(at)
    if type(raw_profile) is not bytes or sha256(raw_profile).hexdigest() != pin.sha256:
        raise ValueError("Profile digest differs from the authorized pin.")
    document = json.loads(raw_profile, object_pairs_hook=unique_members)
    profile = document["profile"]
    context = scope.fields()
    if document["templateVersion"] != "1.0.0" or profile["state"] != "approved" or any(
        profile.get(key) != value for key, value in (("id", pin.id), ("version", pin.version), *context.items())
    ) or not all(exact_text(value) for value in (*context.values(), pin.id, pin.version,
                                                 profile.get("approvedBy"), profile.get("decisionRef"))):
        raise ValueError("An approved profile for the exact scope and publication is required.")

    refs = {ref.flow: ref for ref in publications}
    if (len(refs) != len(publications) or not {"E04", "E16"} <= refs.keys() <= {"E04", "E16", "E17"}
            or any(ref.project_id != scope.project_id for ref in publications)):
        raise ValueError("Input publications must match the profile and project.")
    if native_publication is not None and native_publication.e04 != refs["E04"]:
        raise ValueError("The verified native publication belongs to a different E04.")
    standard_ref = (native_publication.profile_fields() if native_publication is not None
                    else reference_data(refs["E04"]))
    if profile["standardPublicationRef"] != standard_ref:
        raise ValueError("The profile must reference the exact verified Standard publication.")
    if any(row.group == "relations" for row in positions):
        raise ValueError("Relation positions must come from the approved relation rules.")
    rules = document["relationRules"]
    links_to_assess = tuple(relation_positions(rules, objects, links, expected_sets, context,
                                               refs["E16"].revision, addressed=native_publication is not None))
    metrics = calculate_readiness((*positions, *links_to_assess), full_scope_access=True)
    criteria = {}
    for criterion in document["criteria"]:
        category = criterion["category"]
        if category not in CATEGORIES or category in criteria:
            raise ValueError(f"Unknown or duplicate completeness category: {category}")
        metric = metrics[CATEGORIES[category]]
        mandatory = criterion.get("mandatory")
        if metric.unknown or type(mandatory) is not bool:
            outcome = "requires-clarification"
        elif metric.denominator == 0:
            outcome = "not-applicable"
        elif criterion.get("criterionRef") != "all-required-v1" or not exact_text(criterion.get("evidenceRef")):
            outcome = "not-evaluated"
        else:
            outcome = "not-met" if metric.missing else "met"
        if category == "geometry" and metric.known_denominator and "E17" not in refs:
            outcome = "requires-clarification"
        criteria[category] = {**criterion, "outcome": outcome}
    if criteria.keys() != CATEGORIES.keys():
        raise ValueError("The profile must address all five completeness categories.")

    ready = all(
        item["outcome"] in ("met", "not-applicable")
        or (item["mandatory"] is False and not metrics[CATEGORIES[category]].unknown)
        for category, item in criteria.items()
    ) and (not metrics["modelLinks"].known_denominator or "E17" in refs)
    used_lists = set()
    for rule in rules:
        counting = rule.get("counting") or {}
        ref = counting.get("expectedSetRef")
        if (rule.get("mandatory") is True and counting.get("mode") == "per-expected-link" and ref
                and rule.get("applicability", {}).get("state") == "applicable"
                and exact_text(rule.get("requirementRef"))):
            used_lists.add((ref["id"], ref["version"]))
    baseline = {
        "algorithmVersion": ALGORITHM_VERSION, "evaluatedAt": at.isoformat(), "scope": context,
        "profilePin": asdict(pin), "profileBytesBase64": b64encode(raw_profile).decode("ascii"),
        "publications": [reference_data(ref) for ref in sorted(publications, key=lambda ref: ref.flow)],
        "nativeStandardPublication": native_publication.profile_fields() if native_publication else None,
        "expectedPairLists": [{"id": key[0], "version": key[1],
                               "bytesBase64": b64encode(expected_sets[key]).decode("ascii")
                               if key in expected_sets else None}
                              for key in sorted(used_lists)],
        "criteria": criteria, "metrics": {name: {**asdict(metric), "denominator": metric.denominator,
                                                "status": metric.status}
                                          for name, metric in metrics.items()},
        "objects": [asdict(row) for row in objects], "links": [asdict(row) for row in links],
        "positions": [asdict(position) for position in (*positions, *links_to_assess)],
        "completeUnderProfile": ready,
    }
    return json.dumps(baseline, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
