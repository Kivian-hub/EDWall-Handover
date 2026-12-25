import json
from hashlib import sha256
from pathlib import Path

import pytest

from handover.build_prototype import demo_snapshots, render_prototype
from handover.intake import IntakeError
from handover.register import materialize_register


def test_same_tag_opens_distinct_instances_with_pinned_evidence():
    newer, older = demo_snapshots()
    previous, current = (
        next(row for row in snapshot["entries"] if row["tag"] == "M-007")
        for snapshot in (older, newer)
    )
    assert (previous["objectId"], previous["objectRevision"]) == ("EQ-007", "R02")
    assert (current["objectId"], current["objectRevision"]) == ("EQ-031", "R01")
    assert previous["properties"][0]["value"] == "90"
    assert current["properties"][0] == {
        "attributeId": "power", "value": "110", "unit": "kW",
        "decisionId": "D-031", "evidenceId": "EV-031",
    }
    assert current["bindings"] == [
        {"elementId": "mesh-031", "modelRevision": "M04", "evidenceId": "MODEL-EV-31"}
    ]
    assert current["modelApplicability"] == {"status": "required"}
    assert current["relations"][0]["objectId"] == "DOC-014"
    assert current["relations"][0]["decisionId"] == "D-032"
    assert [src["revision"] for src in newer["sources"]] == ["STD-01", "AU-03", "3D-04"]


def test_disputed_input_cannot_materialize_register():
    folder = Path(__file__).resolve().parents[2] / "fixtures/ho-1-pre"
    audit = json.loads((folder / "e16.json").read_bytes())
    audit["objects"][0]["values"][0]["status"] = "disputed"
    with pytest.raises(IntakeError, match="NOT_APPROVED"):
        materialize_register((folder / "e04.json").read_bytes(), json.dumps(audit).encode(),
                             (folder / "e17.json").read_bytes())


def test_register_preserves_nonapplicability_reason_without_e17():
    folder = Path(__file__).resolve().parents[2] / "fixtures/ho-1-pre"
    standard_raw = (folder / "e04.json").read_bytes()
    audit = json.loads((folder / "e16.json").read_bytes())
    audit["relations"] = []
    audit["objects"] = [row for row in audit["objects"] if row["classId"] == "load-sheet"]
    view = materialize_register(standard_raw, json.dumps(audit).encode())
    entry, = view["entries"]
    assert entry["modelApplicability"] == {
        "status": "not-applicable", "reason": "Document reference has no geometry.",
    }
    assert entry["bindings"] == []
    assert view["sources"][0]["sha256"] == sha256(standard_raw).hexdigest()


def test_embedded_data_roundtrips_without_closing_script_element():
    snapshots = demo_snapshots()
    snapshots[0]["entries"][0]["tag"] = '</script><img src="x">'
    html = render_prototype(snapshots)
    data = html.split('<script id="snapshot-data" type="application/json">', 1)[1].split("</script>", 1)[0]
    assert "<" not in data
    assert json.loads(data) == snapshots
    assert html.count("</script>") == 2
