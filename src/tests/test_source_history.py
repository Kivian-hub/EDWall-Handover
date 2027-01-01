"""A new transport revision must never relabel the previous DS approval."""
import json

import pytest

from handover.addressed import digest
from handover.bound_audit import _history, _source_revision, source_history_pin
from handover.intake import IntakeError


def setup_case():
    position = dict(project="P", package="DS", objectId="T", revision="01", tag="tag",
                    classId="class", code="code", globalId="id")
    calendar = "Пакет;Версия DS;Состояние;Подрядчик\nDS;02;Принят;A\n".encode()
    tags = "Пакет;Подрядчик;ID;Тег;Код;Класс;GlobalId\nDS;A;T;tag;code;class;id\n".encode()
    events = []
    previous = "registered"
    for version, (action, role, status) in enumerate((
        ("prepare", "R03", "prepared"), ("technical_decision", "R06", "substantiated"),
        ("review", "R02", "reviewed"), ("approve", "R05", "approved"),
        ("release", "R05", "issued"), ("accept", "R14", "accepted"),
    ), 1):
        events.append(dict(action=action, actor=role, role=role, status=status, previous=previous,
                           version=version, at="2026-11-30T00:00:00+00:00", sourceSha256=digest(tags),
                           object="DS", project="P", revision="02", author="R01", id=str(version),
                           reason="review", ref="file"))
        previous = status
    prior = dict(kind="validated", projectId="S", packageId="E16-X", revision="02", manifestSha256="1"*64)
    evidence = dict(approver="R05", author="R03", reviewer="R02", approval=events[3], decisions=events,
                    purpose="E16", recipient="Handover", sourcePackage="DS", projectCode="P", objectId="T",
                    objectRevision="01", GlobalId="id", reference=prior)
    raw = json.dumps(evidence).encode()
    args = dict(calendar=calendar, tags=tags, previous_evidence=raw, position=position,
                calendar_sha256=digest(calendar), tags_sha256=digest(tags), previous_sha256=digest(raw))
    release = dict(prior, revision="03", manifestSha256="2"*64)
    return args, dict(evidence, reference=release), release


def test_preserve_source_review():
    args, current, release = setup_case()
    position, source = args["position"], args["tags_sha256"]
    with pytest.raises(IntakeError, match="HISTORY_MISMATCH"):
        _history(current, position, _source_revision(position, current, release, source), source)
    position["sourceHistory"] = source_history_pin(**args)
    proof = {k: v for k, v in args.items() if k != "position"}
    with pytest.raises(IntakeError, match="MISSING_SOURCE"):
        _source_revision(position, current, release, source)
    revision = _source_revision(position, current, release, source, proof)
    assert revision == "02" and release["revision"] == "03"
    assert _history(current, position, revision, source) == current["decisions"]
    for change in ({"projectId": "wrong"}, {"packageId": "Y"}, {"revision": "02"},
                   {"revision": "01"}, {"revision": "x"}, {"manifestSha256": "1"*64}):
        with pytest.raises(IntakeError):
            _source_revision(position, current, dict(release, **change), source, proof)
    with pytest.raises(IntakeError):
        _source_revision(position, current, release, "0"*64, proof)
    for key, anchor in (("calendarSha256", "calendar_sha256"), ("evidenceSha256", "previous_sha256"),
                        ("tagsSha256", "tags_sha256")):
        changed = dict(position, sourceHistory=dict(position["sourceHistory"], **{key: digest(b"other")}))
        with pytest.raises(IntakeError, match="HISTORY_MISMATCH"):
            _source_revision(changed, current, release, source, proof)
        with pytest.raises(IntakeError, match="DIGEST_MISMATCH"):
            _source_revision(changed, current, release, source, dict(proof, **{anchor: digest(b"other")}))
    current["decisions"][0]["reason"] = "different"
    with pytest.raises(IntakeError):
        _source_revision(position, current, release, source, proof)


@pytest.mark.parametrize("file", ["calendar", "tags", "previous_evidence"])
def test_anchors_must_match(file):
    args, _, _ = setup_case()
    args[file] += b" "
    with pytest.raises(IntakeError, match="DIGEST_MISMATCH"):
        source_history_pin(**args)


@pytest.mark.parametrize("edit", ["duplicate", "draft", "revision", "tag", "actor"])
def test_refuse_wrong_source_even_when_rehashed(edit):
    args, _, _ = setup_case()
    if edit == "duplicate":
        args["calendar"] += args["calendar"].splitlines(keepends=True)[1]
    elif edit == "draft":
        args["calendar"] = args["calendar"].replace("Принят".encode(), "Черновик".encode())
    elif edit == "revision":
        args["calendar"] = args["calendar"].replace(b"02", b"03")
    elif edit == "tag":
        args["tags"] = args["tags"].replace(b";tag;", b";other;")
    else:
        args["previous_evidence"] = args["previous_evidence"].replace(b'R02', b'R03')
    for source, target in (("calendar", "calendar"), ("tags", "tags"), ("previous_evidence", "previous")):
        args[target + "_sha256"] = digest(args[source])
    with pytest.raises(IntakeError):
        source_history_pin(**args)
