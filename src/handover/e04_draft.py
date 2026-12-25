"""Read-only Handover adapter for pinned E04 draft publications."""

from collections.abc import Mapping
from dataclasses import dataclass

from edwall_contracts.package import inspect_package
from edwall_contracts.standard import inspect_standard
from tectum.contracts.validation import parse

from .intake import InputReference, NativePublicationReference, require


PROFILE_VERSION = "0.2.0"
PROJECT_PROFILE_VERSION = "0.3.0"
SECTION_KEYS = {
    "documents": "ruleId", "relations": "ruleId",
    "geometry": "classId", "completeness": "category",
}


@dataclass(frozen=True)
class DraftE04Trust:
    """Reference already authorized by the receiving operator's publication catalog."""

    project_id: str
    scope: str | None
    manifest_sha256: str | None
    profile_version: str = PROFILE_VERSION


@dataclass(frozen=True)
class DraftProjectProfile:
    raw: bytes
    id: str
    version: str
    sha256: str
    native_publication: NativePublicationReference
    expected_sets: tuple[tuple[tuple[str, str], bytes], ...]


@dataclass(frozen=True)
class DraftE04Preview:
    reference: InputReference
    scope: str
    stage_id: str
    classes: tuple[dict, ...]
    attributes: tuple[dict, ...]
    documents: tuple[dict, ...]
    relations: tuple[dict, ...]
    geometry: tuple[dict, ...]
    completeness: tuple[dict, ...]
    tag_rules: tuple[dict, ...]
    unknown: tuple[tuple[str, str], ...]
    project_profile: DraftProjectProfile | None = None

    def require_known_applicability(self) -> None:
        """Guard downstream assessment. E16 and E17 are still evaluated separately."""
        require(not self.unknown, "UNKNOWN_APPLICABILITY", self.unknown)


def inspect_draft_e04(raw_manifest: bytes, files: Mapping[str, bytes], *,
                      trust: DraftE04Trust) -> DraftE04Preview:
    """Verify synthetic bytes through Contracts and expose structural preview only."""
    members = dict(files)
    require(trust.profile_version in (PROFILE_VERSION, PROJECT_PROFILE_VERSION),
            "UNSUPPORTED_PROFILE", "E04")
    checked = inspect_package(
        raw_manifest, members, project_id=trust.project_id, purpose="E04", training=True,
        expected_profile_version=trust.profile_version, expected_scope=trust.scope,
        expected_manifest_sha256=trust.manifest_sha256,
    )
    require(checked.synthetic, "SYNTHETIC_INPUT_REQUIRED", "manifest.synthetic")
    payload = parse(members["data/payload.json"])
    native_path = "data/native.zip" if payload["format"] == "csv" else "data/native.xlsx"
    native = inspect_standard(members[native_path], payload["format"],
                              expected_version=payload["nativeVersion"], expected_project=checked.project_id)
    scoped_classes = {row["classId"] for row in payload["classes"]}
    stage_id = payload["stageId"]
    attributes = tuple(
        {"ruleId": row["id"], "classId": row["class_id"], "attributeId": row["attribute_id"],
         "stageId": row["stage_id"], "state": row["state"]}
        for row in native.tables["Requirements"]
        if row["class_id"] in scoped_classes and row["stage_id"] == stage_id
    )
    unknown = tuple(("attributes", row["ruleId"]) for row in attributes if row["state"] == "undetermined")
    unknown += tuple((section, row[key]) for section, key in SECTION_KEYS.items() for row in payload[section]
                     if row["state"] == "undetermined")
    reference = InputReference("E04", checked.project_id, checked.package_id, checked.revision,
                               checked.manifest_sha256)
    project_profile = None
    if trust.profile_version == PROJECT_PROFILE_VERSION:
        pin = payload["projectProfile"]
        raw_profile = members["data/project-profile.json"]
        document = parse(raw_profile)
        expected = {}
        for rule in document["relationRules"]:
            counting = rule.get("counting") or {}
            if counting.get("mode") == "per-expected-link":
                ref = counting.get("expectedSetRef")
                if ref is not None:
                    path = f"data/expected-pairs/{ref['id']}.json"
                    if path in members:
                        expected[(ref["id"], ref["version"])] = members[path]
        project_profile = DraftProjectProfile(
            raw_profile, pin["id"], pin["version"], pin["sha256"],
            NativePublicationReference(reference, native.package_id, native.publication_sha256),
            tuple(sorted(expected.items())),
        )
        unknown += tuple(("relations", rule["id"]) for rule in document["relationRules"]
                        if rule["mandatory"] is None or
                        (rule["mandatory"] and rule["applicability"]["state"] == "undetermined"))
        unknown += tuple(("completeness", row["category"]) for row in document["criteria"]
                         if row["mandatory"] is None)
    return DraftE04Preview(
        reference,
        trust.scope, stage_id, tuple(payload["classes"]), attributes, tuple(payload["documents"]),
        tuple(payload["relations"]), tuple(payload["geometry"]), tuple(payload["completeness"]),
        tuple(row for row in native.tables["ClassRules"] if row["class_id"] in scoped_classes),
        unknown, project_profile,
    )
