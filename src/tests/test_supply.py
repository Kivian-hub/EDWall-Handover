"""Invented, deliberately small test values. No supplier or Audit evidence is generated here."""
from datetime import datetime, timezone
import sqlite3
from contextlib import closing
from hashlib import sha256

import pytest

from handover.auth import AuthStore
from handover.followup import encode
from handover.intake import IntakeError
from handover.supply import validated
from handover.supply_workflow import ORDER, STEPS, SupplyReview


def pin(raw):
    return sha256(raw).hexdigest()


def example(code="NPS"):
    stamp = "2026-01-01T12:00:00+00:00"
    base = dict(project=code, training=True, accounts={k: code+"-"+k for k in STEPS.values()},
                anchors=[], sourceSha256="1"*64, history={"Calendar": [{"Пакет": code+"-DS-202611-02-A",
                "Подрядчик": "A", "Состояние": "Принят", "Срез на": "2026-11-30",
                "Факт выдачи": "2026-11-24", "Решение заказчика от": "2026-11-27",
                "Версия DS": "02"}], "Comments": [], "Responses": []},
                originalEam=[{"Актив": code+"-A001-R"}], periods=[dict(date="2026-01-01", missing=[])],
                queries=[], defects=[])
    items, eam = [], []
    pdf = pin(b"%PDF-unit")
    for n in range(1, 49):
        row = code + f"-S{n:03}"
        ident = dict(rowId=row, tagId=code+f"-T{n}", tag=f"tag{n}", eq=f"item{n}", serial=f"serial{n}",
                     order="test", contract="test", globalId=f"unit{n}", asset=code+f"-A{n:03}",
                     supplier="V01" if n <= 24 else "V02", classId="test", model="test", system="test")
        base["anchors"].append(dict(identity=ident))
        docs = {k: dict(rowId=row, tagId=ident["tagId"], sha256=pdf, page=1)
                for k in ("passport", "asBuilt", "operating")}
        audit = dict(ident, actor="unit", at=stamp, decision="unit", documentSha256=pdf, open=[],
                     relations=["unit"], supplySha256="2"*64, evidenceSha256="3"*64,
                     status="accepted", complete=True)
        eam.append(dict(ident, criticality="X", period=1))
        items.append(dict(eam[-1], projectCode=code, training=True, docs=docs, audit=audit, confirmed=True,
                          owner="unit", revision="02", corrections=[]))
    flow = [dict(step=s, actor="unit"+str(i), id=str(i), parent=str(i-1), project=code, at=stamp,
                 package=code+"-Supply", training=True, evidenceSha256="7"*64, previousSha256="1"*64,
                 sourceSha256=("1" if i<2 else "2")*64, full=True)
            for i, s in enumerate(("inspect", "refer", "correct", "receive", "recheck", "transfer"))]
    return dict(schema="handover.supply/1", project=code, training=True, edition="02", flow=flow,
                sourceSha256="1"*64, supplySha256="2"*64, auditSha256="4"*64, complete=True, baseline=base,
                items=items, eam=eam, registry=dict(project=code, tags=48, equipment=48, complete=True,
                sha256=pin(b"unit"), csvSha256=pin(b"unit"), manifestSha256="6"*64),
                resolution=dict(rowId=code+"-S001", actor=code+"-R15", old=code+"-A001-R",
                                asset=code+"-A001", basis="test", sha256="5"*64))


def test_customer_calendar_requires_dated_evidence():
    policy = example()
    validated(policy)
    calendar = policy["baseline"]["history"]["Calendar"]
    october = {"Подрядчик": "B", "Состояние": "Принят", "Срез на": "2026-10-31", "Пакет": "NPS-DS-202610-01-B",
               "Факт выдачи": "2026-10-24", "Решение заказчика от": "2026-10-29", "Версия DS": "01"}
    calendar.insert(0, october)
    validated(policy)
    calendar.insert(0, october.copy())
    with pytest.raises(IntakeError, match="history"):
        validated(policy)
    calendar.pop(0)
    calendar[0].pop("Факт выдачи")
    with pytest.raises(IntakeError, match="history"):
        validated(policy)


@pytest.mark.parametrize("key", ["rowId", "tagId", "supplier", "eq", "asset", "globalId", "serial", "classId",
                                 "system", "tag", "model", "order", "contract", "confirmed", "training"])
def test_foreign_member(key):
    obj = example()
    assert len(validated(obj)) == 48
    obj["items"][0][key] = "foreign"
    with pytest.raises(IntakeError):
        validated(obj)


@pytest.mark.parametrize("change", ["hold", "missing", "duplicate", "old", "late", "actor", "approval", "pdf"])
def test_blocker(change):
    p = example()
    item = p["items"][0]
    if change == "hold":
        item["audit"]["open"].append("blocking")
    elif change == "missing":
        p["items"].pop()
    elif change == "duplicate":
        p["eam"][1] = p["eam"][0]
    elif change == "old":
        p["eam"][0]["asset"] += "-R"
    elif change == "late":
        item["audit"]["at"] = "2222-12-01T01:01:01Z"
    elif change == "actor":
        item["audit"]["actor"] = "NPS-R14"
    elif change == "approval":
        item["audit"]["status"] = "staged"
    else:
        item["docs"]["passport"]["sha256"] = "0"*64
    with pytest.raises(IntakeError):
        validated(p)


def test_snapshot_scope_recovery(tmp_path):
    obj = example()
    path = tmp_path / "project.json"
    path.write_bytes(encode(obj))
    (tmp_path/"docs").mkdir()
    (tmp_path/"docs"/(pin(b"%PDF-unit")+".pdf")).write_bytes(b"%PDF-unit")
    for name in ("register.csv", "registry.zip"):
        (tmp_path/name).write_bytes(b"unit")
    auth = AuthStore(tmp_path/"auth.db")
    at = datetime.now(timezone.utc)
    sessions = {}
    for role, account in obj["baseline"]["accounts"].items():
        auth.add_user(account, "unit-only-" + role, role="scoped")
        sessions[role] = auth.create_session(account, at=at)

    def open_store():
        return SupplyReview(path, pin(path.read_bytes()), auth)
    store = open_store()
    events = {}
    for step in ORDER:
        data = dict(action=step, reason="unit only", subject=store.subject, requestId=step)
        if step in ("issue", "present", "trial"):
            data["members"] = [i["rowId"] for i in store.items]
        if step == "remark":
            data.update(rowId="NPS-S001", field="asset", due="2222-12-12")
        if step in ("receipt", "decision"):
            info = events["issue"]["evidence"]
            data.update(archiveSha256=info["archiveSha256"], recipientId="NPS-R14",
                        packageSha256=info["E20"]["packageSha256"])
        if step == "decision":
            data["outcome"] = "accepted"
        user = sessions[STEPS[step]]
        first = store.request(user, at, data)
        events[step] = first["event"]
        assert not first["replayed"]
        store = open_store()
        assert store.request(user, at, data)["replayed"]
        with pytest.raises(PermissionError):
            store.request(user, at, dict(data, reason="changed"))
    with closing(sqlite3.connect(auth.path)) as db, db:
        db.execute("DELETE FROM supply_events WHERE action='trial'")
    with pytest.raises(PermissionError):
        store.request(sessions["R15"], at, {"action": "view"})


@pytest.mark.parametrize("missing", range(6))
def test_correction_step_required(missing):
    policy = example()
    policy["flow"].pop(missing)
    with pytest.raises(IntakeError):
        validated(policy)


@pytest.mark.parametrize("key,value", [("full", False), ("actor", "unit2"), ("parent", "wrong"),
                                       ("sourceSha256", "9"*64), ("package", "other")])
def test_repeat_is_independent_and_complete(key, value):
    policy = example()
    policy["flow"][4][key] = value
    with pytest.raises(IntakeError):
        validated(policy)


def test_bind_audit_reports_diagnostic_on_excluded_supply():
    from types import SimpleNamespace
    from handover.supply_audited import bind_audit
    order = SimpleNamespace(code="NPS", after="a" * 64)
    decisions = {"training": True, "acceptedByCustomer": False, "project": "NPS", "edition": "02", "supplySha256": "a" * 64}
    supply = {"training": True, "projectCode": "NPS", "sourceSha256": "a" * 64, "complete": False, "excluded": ["NPS-S001"]}
    audit = SimpleNamespace(json=lambda name: decisions if name == "decisions" else supply)
    with pytest.raises(PermissionError, match="Incomplete or excluded Audit supply cannot enter Handover"):
        bind_audit(order, audit)


@pytest.mark.parametrize("status", ["rejected", "unresolved"])
def test_audit_acceptance_rejects_unaccepted_rows(status):
    from handover.supply_audited import audit_acceptance_error
    decisions = {"project": "NPS", "rows": [{"row": "NPS-S001", "status": "accepted"},
                                                  {"row": "NPS-S002", "status": status}]}
    supply = {"projectCode": "NPS", "complete": True, "excluded": []}
    error = audit_acceptance_error("NPS", decisions, supply)
    assert error == f"Unaccepted Audit row NPS-S002 (status='{status}') cannot enter Handover"


def test_audit_acceptance_rejects_status_only_rows():
    from handover.supply_audited import audit_acceptance_error
    decisions = {"project": "NPS", "rows": [{"row": "NPS-S001", "status": "accepted"}]}
    supply = {"projectCode": "NPS", "complete": True, "excluded": []}
    assert audit_acceptance_error("NPS", decisions, supply)


def test_preflight_form_offers_the_original_download():
    from handover.epc_http import page
    html = b"".join(page(lambda *args: None, {}, True, True)).decode()
    assert 'id="audit-package"' in html and 'id="audit-supply"' in html
    assert 'id="audit-package"' not in b"".join(page(lambda *args: None, {}, True, False)).decode()


def test_read_only_precheck_validates_both_files():
    from handover.supply_audited import audit_acceptance_error
    from handover.scoped import fingerprint
    pin = "b" * 64
    rows = [dict(row="TEST-S%03d" % n, status="accepted", decision=str(n), objectId=str(n),
                 tag=str(n), equipment=str(n), serial=str(n), documents=[], relations=[],
                 source=dict(supplySha256=pin)) for n in range(1, 49)]
    items = [dict(line=r["row"], decisionId=r["decision"], id=r["objectId"], tag=r["tag"],
                  equipment=r["equipment"], serial=r["serial"], documents=[], relations=[],
                  evidenceSha256=fingerprint(r)) for r in rows]
    decisions = dict(project="TEST", rows=rows, training=True, edition="02",
                     acceptedByCustomer=False, supplySha256=pin)
    supply = dict(projectCode="TEST", schema="edwall.audit.accepted-supply/1", training=True,
                  complete=True, excluded=[], items=items, sourceSha256=pin)
    assert audit_acceptance_error("TEST", decisions, supply) is None
    for changed in (dict(decisions, rows=rows[:-1]), dict(decisions, rows=rows[:-1]+[rows[0]]),
                    dict(decisions, rows=[dict(rows[0], tag="Other"), *rows[1:]])):
        assert audit_acceptance_error("TEST", changed, supply)
    for changed in (dict(supply, items=None), dict(supply, sourceSha256="d"*64),
                    dict(supply, items=items[:-1]+[items[0]])):
        assert audit_acceptance_error("TEST", decisions, changed)
