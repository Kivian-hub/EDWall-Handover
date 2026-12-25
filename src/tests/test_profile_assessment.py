from base64 import b64decode
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

import pytest

from handover.build_prototype import demo_snapshots
from handover.intake import InputReference
from handover.profile_assessment import AssessmentScope, ProfilePin, assess_and_freeze
from handover.profile_relations import AssessedLink, ScopedObject


PROFILE = Path(__file__).resolve().parents[2] / "fixtures/project-profile/approved-per-source.json"
SCOPE = AssessmentScope("HO-SYN-01", "delivery", "SYN-CUSTOMER", "SYN-AREA")
P1, P2, M1, M2 = (("P-01", "R1"), ("P-02", "R1"), ("M-01", "R1"), ("M-02", "R1"))
OBJECTS = tuple(ScopedObject(key, kind, "example-" + kind)
                for key, kind in ((P1, "pump"), (P2, "pump"), (M1, "motor"), (M2, "motor")))
AT = datetime(2026, 12, 23, 14, tzinfo=timezone.utc)


def encode(value):
    return json.dumps(value).encode()


def pin(raw):
    data = json.loads(raw)["profile"]
    return ProfilePin(data["id"], data["version"], sha256(raw).hexdigest())


@pytest.fixture
def evidence():
    _, old = demo_snapshots()
    refs = tuple(InputReference(item["flow"], item["projectId"], item["packageId"],
                                item["revision"], item["sha256"]) for item in old["sources"])
    link = AssessedLink(P1, M1, "example-drive", SCOPE.scope_id, refs[1].revision, True, "EV-1")
    links = (link, replace(link, evidence_id="EV-DUP"), replace(link, source=M1, target=P2),
             replace(link, source=P2, confirmed=False),
             replace(link, source=P2, revision="AU-WRONG"),
             replace(link, source=P2, scope_id="OTHER-AREA"))
    return dict(scope=SCOPE, publications=refs, at=AT, objects=OBJECTS, links=links, positions=(),
                expected_sets={}, full_scope_access=True)


def result(profile, evidence):
    return json.loads(assess_and_freeze(profile, pin=pin(profile), **evidence))


def test_both_counting_modes_and_old_baseline_replay(evidence):
    first = PROFILE.read_bytes()
    snapshot = assess_and_freeze(first, pin=pin(first), **evidence)
    original = json.loads(snapshot)
    metric = original["metrics"]["relations"]
    assert (metric["numerator"], metric["known_denominator"]) == (1, 2)
    assert original["criteria"]["relations"]["outcome"] == "not-met"
    stricter = json.loads(first)
    stricter["relationRules"][0]["counting"]["minimumConfirmed"] = 2
    assert result(encode(stricter), evidence)["metrics"]["relations"]["numerator"] == 0

    revised = json.loads(first)
    revised["profile"]["version"] = "2"
    rule = revised["relationRules"][0]
    pair_rows = [{"source": source, "target": target,
                  "applicability": {"state": "applicable", "basisRef": "fixture-approved-pair"}}
                 for source, target in ((P1, M1), (P2, M1), (P2, M2))]
    pairs = encode(dict(id="LIST-1", version="1", ruleId=rule["id"], pairs=pair_rows, **SCOPE.fields()))
    rule["counting"] = {"mode": "per-expected-link",
                        "expectedSetRef": {"id": "LIST-1", "version": "1", "sha256": sha256(pairs).hexdigest()}}
    changed = {**evidence, "expected_sets": {("LIST-1", "1"): pairs}}
    later = result(encode(revised), changed)
    assert (later["metrics"]["relations"]["numerator"], later["metrics"]["relations"]["known_denominator"]) == (1, 3)
    assert b64decode(later["expectedPairLists"][0]["bytesBase64"]) == pairs
    with pytest.raises(ValueError, match="expected-pair list digest"):
        result(encode(revised), {**changed, "expected_sets": {("LIST-1", "1"): pairs + b" "}})
    duplicated = json.loads(pairs)
    duplicated["pairs"].append(duplicated["pairs"][0])
    duplicate_bytes = encode(duplicated)
    invalid = json.loads(encode(revised))
    invalid["relationRules"][0]["counting"]["expectedSetRef"]["sha256"] = sha256(duplicate_bytes).hexdigest()
    with pytest.raises(ValueError, match="Duplicate expected pair"):
        result(encode(invalid), {**changed, "expected_sets": {("LIST-1", "1"): duplicate_bytes}})
    saved_refs = tuple(InputReference(item["flow"], item["projectId"], item["packageId"],
                                      item["revision"], item["sha256"]) for item in original["publications"])
    saved_objects = tuple(ScopedObject(tuple(row["key"]), row["class_id"], row["role"])
                          for row in original["objects"])
    saved_links = tuple(AssessedLink(**{**row, "source": tuple(row["source"]), "target": tuple(row["target"])})
                        for row in original["links"])
    recovered = assess_and_freeze(b64decode(original["profileBytesBase64"]),
                                  pin=ProfilePin(**original["profilePin"]),
                                  scope=SCOPE, publications=saved_refs, at=datetime.fromisoformat(original["evaluatedAt"]),
                                  objects=saved_objects, links=saved_links, positions=(), expected_sets={},
                                  full_scope_access=True)
    assert recovered == snapshot
    with pytest.raises(ValueError, match="Profile digest"):
        assess_and_freeze(encode(revised), pin=pin(first), **changed)


def test_unknown_mandatory_blocks_and_documented_nonapplicability_is_excluded(evidence):
    profile = json.loads(PROFILE.read_bytes())
    rule = profile["relationRules"][0]
    rule["applicability"] = {"state": "undetermined", "basisRef": None}
    unknown = result(encode(profile), evidence)
    assert unknown["metrics"]["relations"]["unknown"] == [[rule["id"], "rule"]]
    assert unknown["metrics"]["relations"]["denominator"] is None
    assert unknown["criteria"]["relations"]["outcome"] == "requires-clarification"
    assert not unknown["completeUnderProfile"]

    rule["applicability"] = {"state": "not-applicable", "basisRef": "signed-synthetic-scope"}
    excluded = result(encode(profile), evidence)
    assert excluded["metrics"]["relations"]["known_denominator"] == 0
    assert excluded["metrics"]["relations"]["excluded"][0]["reason"] == "signed-synthetic-scope"
    assert excluded["criteria"]["relations"]["outcome"] == "not-applicable"
    rule["applicability"]["basisRef"] = None
    assert not result(encode(profile), evidence)["completeUnderProfile"]
