"""Receiver checks on an explicitly scoped fictional exercise."""
from datetime import datetime, timezone
import json

import pytest

from handover.addressed import digest
from handover.epc_review import evaluate_grounds, check_asset, ROUTES, BINDING
from handover.epc_assets import trial_bytes, review_trial
from handover.intake import IntakeError
from handover.scoped import fingerprint


def case():
    anchor = dict(projectCode="X", objectId="T", ds="X-02-A", edition="03", passportSha256="a"*64,
                  tagsSha256="b"*64, criticalIssues=["X-H001"], relations=["incoming", "outgoing"],
                  routes={}, responders={})
    passport = dict(position=dict(revision="01", globalId="element"), origin=dict(references={}),
                    values=[dict(slot=f"A{i}", document="D", edition="00") for i in range(1, 9)])
    answer = dict(schema="edwall.handover.grounds/1", training=True, routes=[],
                  **{k: anchor[k] for k in BINDING})
    for name, (role, endpoint) in ROUTES.items():
        key = digest(endpoint.encode())
        passport["origin"]["references"][endpoint] = {"manifestSha256": key}
        anchor["responders"][role] = "X-" + role
        refs = dict(requestSha256=digest(name.encode()), parentSha256="0"*64, currentSha256=key)
        anchor["routes"][name] = dict(refs, notBefore="2026-01-01T00:00:00+00:00")
        answer["routes"].append(dict(refs, purpose=name, at="2026-01-02T00:00:00+00:00",
                                     result="resolved", reason="test", actor="X-" + role))
    for group, action in [("relations", "confirmed"), ("criticalIssues", "closed")]:
        answer[group] = dict(complete=True, items=[dict(id=i, result=action, reason="test") for i in anchor[group]])
    return answer, lambda: evaluate_grounds(anchor, json.dumps(answer).encode(), passport,
                                             datetime(2026, 1, 3, tzinfo=timezone.utc))


def test_scope_ready_does_not_issue():
    _, run = case()
    outcome = run()
    assert outcome["ready"] and not outcome["releaseAllowed"]
    assert outcome["metrics"]["relations"]["denominator"] == 2


@pytest.mark.parametrize("group", ["criticalIssues", "relations"])
def test_no_scope_by_omission(group):
    answer, run = case()
    answer[group]["items"][0]["result"] = "open"
    assert not run()["ready"]
    answer[group]["items"].pop(0)
    assert not run()["ready"] and run()["metrics"][group]["denominator"] is None


@pytest.mark.parametrize("index", range(3))
def test_staging_is_not_resolution(index):
    answer, run = case()
    answer["routes"][index]["result"] = "staged"
    assert not run()["ready"]
    answer["routes"][index]["actor"] = "wrong"
    with pytest.raises(IntakeError):
        run()


def test_maintenance_response_never_imports():
    lines = [dict(row="X-S001", objectId="X-T", source="X-A001", target="X-A001-R", eligible=False),
             dict(row="X-S002", objectId="X-U", source="X-A002", target="X-A002", eligible=True)]
    assets = check_asset(lines, "X", "X-T")
    rows = [["X-S002", "X-A002"] + ["test"]*8]
    payload = trial_bytes(rows)
    req = dict(project="X", origin="R13", receiver="R15", scope="profile-match", trial=True, asOf="2026-11-30",
               count=1, digest=digest(payload), source={})
    reply = dict(mode="offline_fixture_comparison", project="X", requestSha256=fingerprint(req),
                 payloadSha256=digest(payload), checked=1, lines=["X-S002"], status="checked_not_imported",
                 imported=0, externalConnection=False, excludedKey="X-S001", ownerDecision=None)
    details = dict(records=rows, request=req, response=reply, sources={})
    assert review_trial("X", assets, details)["response"]["imported"] == 0
    for key, value in [("imported", 1), ("ownerDecision", "approved"), ("lines", ["X-S001"]),
                       ("requestSha256", "0"*64)]:
        with pytest.raises(IntakeError):
            review_trial("X", assets, dict(details, response=dict(reply, **{key: value})))
