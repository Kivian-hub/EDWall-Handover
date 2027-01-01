"""Local intake, isolation, corrections and the separate decision makers."""
from datetime import datetime, timezone
import json

import pytest

from handover.auth import AuthStore
from handover.intake import IntakeError
from handover.intake_preview import check_binding, compare_values
from handover.addressed import digest
from handover.scoped import Catalogue, fingerprint
from handover.submissions import inspect_submission, TABLES


def test_binding_is_local_and_unambiguous():
    fields = dict(projectCode="NPS", reference={"projectId": "standard-original"})
    local = dict(schema="edwall.project-binding/1", localProjectId="here", projectCode="NPS",
                 fieldsSha256=digest(b"fields"), ifcSha256=digest(b"model"), e04=fields["reference"])
    grant = dict(localProjectId="here", active=True, binding=local)

    def validate(grants, offered=local):
        return check_binding("here", grants, offered, fields, b"fields", digest(b"model"))

    assert validate([grant]) == local
    for grants in ([], [grant, grant], [dict(grant, active=False)]):
        with pytest.raises(IntakeError):
            validate(grants)
    for key in local:
        with pytest.raises(IntakeError):
            validate([grant], {**local, key: "substitution"})


def test_distinct_verification_and_revocation(tmp_path):
    auth = AuthStore(tmp_path / "users.sqlite")
    users = {"staff": "R03", "policy": "R05", "lead": "R05", "admin": "R17"}
    at = datetime.now(timezone.utc)
    tokens = {}
    for name in users:
        auth.add_user(name, "synthetic", role="scoped")
        tokens[name] = auth.create_session(name, at=at)
        with pytest.raises(ValueError):
            auth.grant_capability(name, "read")
    with pytest.raises(ValueError):
        auth.add_user("bad", "synthetic", role="scoped", capabilities=["read"])
    area = dict(project="NPS", organization="A", contract="C", discipline="ME", module="M01",
                package="P", revision="01", status="review", object_type="submission", object_id="item")
    selected = dict(binding=dict(projectCode="NPS"), pins=["E16", "E17"])
    fields = dict(id="item", attachmentSha256=fingerprint(selected))
    records = dict(item=dict(scope=area, fields=fields, author="source"))
    grants = {u: dict(account=u, role=users[u], scope=area, record="item", fields=list(fields),
                      actions=["read", gate]) for u, gate in [("staff", "verify"), ("lead", "authorize")]}
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(dict(format="handover.intake/1", project="NPS", accounts=users,
                                    records=records, grants=grants)))
    cat = Catalogue(path, auth)

    def request(user, action, key, epoch=1):
        return cat.request(tokens[user], at, action, key=key, epoch=epoch, reason="Local pin check")

    for user in grants:
        with pytest.raises(PermissionError):
            request(user, "approve", user, 0)
        request("policy", "approve", user, 0)
        request("admin", "apply", user, 0)
    with pytest.raises(PermissionError):
        request("lead", "authorize", "lead")
    request("staff", "verify", "staff")
    with pytest.raises(PermissionError):
        cat.reviewed("item", selected)
    assert not request("lead", "authorize", "lead")["replayed"]
    assert request("lead", "authorize", "lead")["replayed"]
    assert Catalogue(path, auth).reviewed("item", selected) == selected
    with pytest.raises(PermissionError):
        cat.reviewed("item", dict(selected, pins=["E12"]))
    request("policy", "revoke", "staff")
    with pytest.raises(PermissionError):
        cat.reviewed("item", selected)
    with pytest.raises(PermissionError):
        request("staff", "read", "staff")
    request("policy", "approve", "staff", 2)
    request("admin", "apply", "staff", 2)
    with pytest.raises(PermissionError):
        cat.reviewed("item", selected)


def test_only_verified_fields_are_visible():
    pos = dict(objectId="t", revision="01", tag="P-1", classId="class", code="P",
               globalId="guid", package="a", project="NPS")
    spec = dict(propertyId="capacity", unit="m3/h")
    field = dict(document="D", edition="01", page=1, value="320", correctionId="TD01")
    fact = dict(**pos, **spec, **field, sha256=digest(b"pdf"), slot="A3", completed=True, status="agreed",
                decisionId="decision", author="a", reviewer="b", approver="c", at="2026-12-30T00:00:00Z",
                reason="checked")
    fix = dict(role="R06", state="agreed", slot="A3", tag="P-1", value="320", previous="333", reason="D@01")

    def verify(*rows):
        return compare_values({"projectCode": "NPS"}, {("P", "class"): dict(fields=dict(A3=dict(spec, required=True)))},
                              pos, rows, {("D", "01"): dict(sha256=digest(b"pdf"), pages=1)}, {"TD01": fix},
                              primary={("t", "A3"): field})

    assert verify(fact)[0]["previous"] == "333"
    for change in [dict(status="corrected"), dict(completed=False), dict(approver="a"), dict(page=True),
                   dict(slot="A1"), dict(unit=None), dict(edition="00"), dict(value="333"), dict(correctionId=None)]:
        with pytest.raises(IntakeError):
            verify({**fact, **change})
    for rows in ([], [fact, fact]):
        with pytest.raises(IntakeError):
            verify(*rows)


def test_seven_tables_are_one_revision():
    data = "Пакет;Подрядчик;ID;Изделие;ID связи;Поле\nDS;A;t;e;r;A1\n".encode()
    files = dict.fromkeys(TABLES, data)
    pins = dict.fromkeys(TABLES, dict(rows=1, sha256=digest(data)))
    assert inspect_submission(files, package="DS", contractor="A", expected=pins) == dict.fromkeys(TABLES, 1)
    for values, company in [(files, "B"), (dict(files, Tags=data+b" "), "A"), ({}, "A")]:
        with pytest.raises(IntakeError):
            inspect_submission(values, package="DS", contractor=company, expected=pins)

