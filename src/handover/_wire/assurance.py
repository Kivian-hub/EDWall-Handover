# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Fail-closed evaluation of scoped engineering evidence. No transport side effects.

A caller supplies a trusted requirement list from the published issue and the
authenticated actor IDs. Absence is never interpreted as an exemption.
"""
from dataclasses import dataclass
from datetime import datetime

CHECKS = frozenset({"count", "money", "rule", "completeness"})
ACTIONS = {
    "reader": frozenset({"open"}),
    "author": frozenset({"open", "check", "prepare", "send", "export"}),
    "reviewer": frozenset({"open", "check", "confirm", "reject"}),
    "coordinator": frozenset({"open", "check", "receive", "apply", "retry", "withdraw", "export"}),
    "customer": frozenset({"open", "accept", "reject"}),
    "local": frozenset({"open", "check", "prepare", "send", "receive", "export"}),
}


def required(value):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError("Non-empty original identifier required")
    return value


@dataclass(frozen=True)
class Asset:
    organization: str
    project: str
    site: str
    object_id: str
    position: str
    instance: str
    revision: str
    source_code: str
    aliases: tuple[str, ...] = ()

    def __post_init__(self):
        if not isinstance(self.aliases, tuple):
            raise ValueError("Ordered aliases required")
        for value in (*self.key, self.source_code, *self.aliases):
            required(value)

    @property
    def key(self):
        return (self.organization, self.project, self.site, self.object_id,
                self.position, self.instance, self.revision)

    def matches(self, code):
        return self.source_code == code or code in self.aliases


class AssetIndex:
    """Exact candidates only. An alias or matching tag never resolves a conflict."""

    def __init__(self, assets):
        self._codes = {}
        self._keys = {}
        for asset in assets:
            if not isinstance(asset, Asset) or asset.key in self._keys:
                raise ValueError("An exact asset revision must appear once")
            self._keys[asset.key] = asset
            for code in dict.fromkeys((asset.source_code, *asset.aliases)):
                self._codes.setdefault((asset.organization, asset.project, code), []).append(asset)

    def candidates(self, organization, project, code, *, site=None, position=None, instance=None, revision=None):
        key = tuple(required(value) for value in (organization, project, code))
        selectors = {k: required(v) for k, v in dict(site=site, position=position, instance=instance,
                                                     revision=revision).items() if v is not None}
        return tuple(asset for asset in self._codes.get(key, ())
                     if all(getattr(asset, field) == value for field, value in selectors.items()))

    def exact(self, key, source_code):
        """Only the original source code is accepted for an evidence link."""
        asset = self._keys.get(key)
        if asset is None or asset.source_code != source_code:
            raise ValueError("Source and complete asset revision must match")
        return asset


@dataclass(frozen=True)
class Evidence:
    asset: Asset
    scope: str
    requirement: str
    check: str
    applicability: str
    outcome: str
    fact: str
    locator: str
    author: str
    observed_at: str

    def __post_init__(self):
        if not isinstance(self.asset, Asset) or self.check not in CHECKS:
            raise ValueError("Unknown asset or check")
        if self.applicability not in {"required", "unknown", "excluded"}:
            raise ValueError("Unknown applicability")
        if self.outcome not in {"passed", "failed", "missing", "unknown", "unsupported", "exempt"}:
            raise ValueError("Unknown outcome")
        for field in (self.scope, self.requirement, self.fact, self.locator, self.author):
            required(field)
        stamp = datetime.fromisoformat(required(self.observed_at).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("An offset is required")


def permitted(role, action, actor, author):
    if not all(isinstance(v, str) and v.strip() for v in (actor, author)):
        return False
    return action in ACTIONS.get(role, ()) and (actor != author or action not in {"confirm", "accept", "reject"})


def blockers(asset, scope, requirements, evidence, *, author, reviewer=None, delivered=False):
    """Return reasons preventing a customer decision. Never makes that decision.

    requirements maps requirement ID to (check kind, required/excluded). A
    deliberate exclusion needs a matching evidenced reason. A required set must
    include rules and completeness even when count or costs have no errors.
    """
    required(scope)
    required(author)
    issues = set()
    rows = {}
    for item in evidence:
        if item.asset.key != asset.key or item.asset.source_code != asset.source_code or item.scope != scope:
            issues.add("WRONG_SCOPE")
        if item.requirement in rows:
            issues.add("DUPLICATE_EVIDENCE")
        rows[item.requirement] = item
    if set(rows) - set(requirements):
        issues.add("UNDECLARED_REQUIREMENT")
    mandatory = set()
    for name, (kind, applicability) in requirements.items():
        required(name)
        item = rows.get(name)
        if kind not in CHECKS or applicability not in {"required", "excluded"}:
            issues.add("UNKNOWN_REQUIREMENT")
            continue
        if applicability == "required":
            mandatory.add(kind)
        if not item:
            issues.add("MISSING_EVIDENCE")
        elif item.check != kind or item.applicability != applicability:
            issues.add("APPLICABILITY_MISMATCH")
        elif item.outcome != ("passed" if applicability == "required" else "exempt"):
            issues.add("UNRESOLVED_CHECK")
    if not {"rule", "completeness"} <= mandatory:
        issues.add("INSUFFICIENT_SCOPE")
    if delivered is not True:
        issues.add("NO_DELIVERY")
    if not isinstance(reviewer, str) or not reviewer.strip() or reviewer == author or any(
            reviewer == item.author for item in rows.values()):
        issues.add("NO_INDEPENDENT_REVIEW")
    return tuple(sorted(issues))
