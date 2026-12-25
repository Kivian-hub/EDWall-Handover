"""Calculate completeness from assessed positions in a complete local scope."""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from .register import identity


GROUPS = ("attributes", "documents", "relations", "modelLinks", "criticalIssues")
PositionKey = str | tuple[str, str]


@dataclass(frozen=True)
class Position:
    key: PositionKey
    group: str
    applicability: str
    met: bool
    reason: str = ""


@dataclass(frozen=True)
class Metric:
    numerator: int
    known_denominator: int
    missing: tuple[PositionKey, ...]
    unknown: tuple[PositionKey, ...]
    excluded: tuple[Position, ...]

    @property
    def status(self) -> str:
        if self.unknown:
            return "unknown"
        return "known" if self.known_denominator else "not-applicable"

    @property
    def denominator(self) -> int | None:
        return None if self.unknown else self.known_denominator

    @property
    def share(self) -> Fraction | None:
        denominator = self.denominator
        return Fraction(self.numerator, denominator) if denominator else None


def model_link_positions(register: dict) -> Iterable[Position]:
    """Count the model requirement per exact object revision in a checked register."""
    for entry in register["entries"]:
        applicability = entry["modelApplicability"]
        yield Position(identity(entry), "modelLinks", applicability["status"],
                       bool(entry["bindings"]), applicability.get("reason", ""))


def calculate_readiness(positions: Iterable[Position], *,
                        full_scope_access: bool) -> dict[str, Metric]:
    """Calculate metrics after the caller establishes access to the complete scope."""
    if full_scope_access is not True:
        raise PermissionError("Full scope access is required to calculate completeness.")

    grouped: dict[str, dict[PositionKey, Position]] = {group: {} for group in GROUPS}
    for position in positions:
        if position.group not in grouped:
            raise ValueError(f"Unknown readiness group: {position.group}")
        group = grouped[position.group]
        if position.key in group:
            raise ValueError(f"Duplicate position in {position.group}: {position.key}")
        group[position.key] = position

    metrics = {}
    for name, group in grouped.items():
        required, excluded, unknown = [], [], []
        for position in group.values():
            if position.applicability == "required":
                required.append(position)
            elif position.applicability == "not-applicable" and position.reason.strip():
                excluded.append(position)
            else:
                unknown.append(position.key)
        missing = tuple(item.key for item in required if item.met is not True)
        metrics[name] = Metric(len(required) - len(missing), len(required), missing,
                               tuple(unknown), tuple(excluded))
    return metrics
