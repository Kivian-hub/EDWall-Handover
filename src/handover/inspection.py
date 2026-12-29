"""Recompute synthetic attribute and model readiness from the staged parent bytes."""
from dataclasses import asdict
from datetime import datetime, timedelta
import math

from edwall_contracts.assurance import permitted
from edwall_contracts.inspection import PAYLOAD, PROOF, inspect_facts, read_policy
from edwall_contracts.projection import _shape, _text
from tectum.contracts.validation import digest, parse, require

from .readiness import Position, calculate_readiness
from .staging import reference_data


class Inspection:
    """A deployment selects one immutable scope. Neither the sender nor a URL grants access."""

    def __init__(self, policy, reviewers, capabilities):
        self.policy = policy
        self.expected = read_policy(policy)
        require(type(reviewers) is list and reviewers and all(_text(x) for x in reviewers),
                "inspection.reviewers", "authorized reviewers")
        self.reviewers = frozenset(reviewers)
        self.capabilities = capabilities

    def assess(self, packets, envelopes, actor, slots):
        require("receive-read" in self.capabilities(actor), "inspection.scope", "full scope read", "ACCESS_DENIED")
        standard, observations, audit = (packets[k] for k in ("E04", "E11", "E16"))
        require(parse(envelopes["E04"].manifest)["profileVersion"] == "0.2.0",
                "inspection.standard", "addressed publication", "UNSUPPORTED_SCHEMA")
        require(audit.inputs == (standard.reference, observations.reference) and
                audit.revision == observations.revision, "inspection.parents", "exact standard and data revision",
                "STALE_REVISION")
        for flow in ("E04", "E16", "E17"):
            require(slots.get(flow, {}).get("active") == reference_data(packets[flow].reference),
                    "inspection.active", "active matching parents and candidate", "STATE_CONFLICT")
        facts = envelopes["E11"].files
        report = inspect_facts(self.policy, standard, envelopes["E04"].files,
                               observations, facts, scope=self.expected["scope"])
        self.verify_decision(report, parse(envelopes["E16"].manifest), observations, facts, envelopes["E16"].files)
        geometry, scene = self.verify_geometry(report, packets, envelopes["E17"].files)
        positions = [Position((row["objectId"], row["propertyId"]), "attributes",
                              "required" if row["applicability"] == "required" else "not-applicable",
                              row["outcome"] == "passed", row["reason"]) for row in report["checks"]]
        positions.extend(geometry)
        metrics = calculate_readiness(positions, full_scope_access=True)
        require(all(not m.missing and not m.unknown for m in metrics.values()), "inspection.readiness",
                "complete required data and geometry", "STATE_CONFLICT")
        return dict(scope=report["scope"], stageId=report["stageId"], policySha256=report["policySha256"],
                    organization=report["organization"], assets=report["assets"], checks=report["checks"],
                    metrics={k: asdict(metrics[k]) for k in ("attributes", "modelLinks")},
                    model=scene, customerDecision=None, issued=False)

    def verify_decision(self, report, audit, observations, facts, files):
        require(files.keys() == {PROOF, PAYLOAD, "data/review.json"} and report["eligible"]
                and parse(files[PROOF]) == report, "inspection.report", "recomputed positive checks", "DIGEST_MISMATCH")
        decision = parse(files["data/review.json"])
        _shape(decision, {"id", "at", "reviewer", "author", "approved", "reason", "outcome",
                          "observationsPin", "policySha256"}, "inspection.decision")
        reviewer = decision["reviewer"]
        require(_text(decision["at"]), "inspection.decision.at")
        try:
            at = datetime.fromisoformat(decision["at"])
        except ValueError:
            at = None
        require(at and at.utcoffset() == timedelta(0) and
                at.strftime("%Y-%m-%dT%H:%M:%SZ") == audit["createdAt"], "inspection.decision.at", "issue time")
        require(_text(decision["id"]), "inspection.decision.id")
        require(_text(reviewer) and reviewer in self.reviewers and _text(decision["author"])
                and permitted("reviewer", "confirm", reviewer, decision["author"])
                and all(row.get("author") != reviewer for row in report["checks"]),
                "inspection.reviewer", "authorized independent reviewer", "ACCESS_DENIED")
        require(decision["outcome"] == "publish" and _text(decision["reason"])
                and decision["observationsPin"] == reference_data(observations.reference)
                and decision["policySha256"] == report["policySha256"]
                and decision["approved"] == report["selected"] and all(type(n) is int for n in decision["approved"]),
                "inspection.decision", "exact reviewed selection", "DIGEST_MISMATCH")
        rows = parse(facts[PAYLOAD])["observations"]
        expected = []
        for index in report["selected"]:
            proof = dict(inputId=observations.package_id, inputRevision=observations.revision,
                         fileSha256=digest(facts[PAYLOAD]), locator=f"{PAYLOAD}#/observations/{index}")
            expected.append(rows[index] | dict(evidence=proof, status="agreed", decisionId=decision["id"]))
        require(parse(files[PAYLOAD]) == dict(values=expected, links=[]), "inspection.values",
                "only values from reviewed observations", "DIGEST_MISMATCH")

    @staticmethod
    def verify_geometry(report, packets, files):
        model = packets["E17"]
        require(model.inputs == (packets["E04"].reference, packets["E16"].reference),
                "inspection.model.parents", "matching standard and data", "STALE_REVISION")
        data = parse(files[PAYLOAD])
        _shape(data, {"snapshot", "modelRevision", "objects", "checks"}, "inspection.model")
        snapshot = data["snapshot"]
        _shape(snapshot, {"path", "sha256"}, "inspection.snapshot")
        path = snapshot["path"]
        require(path == "data/scene.json" and files.keys() == {PAYLOAD, path}
                and bool(files[path]) and digest(files[path]) == snapshot["sha256"],
                "inspection.snapshot", "pinned model", "DIGEST_MISMATCH")
        scene = parse(files[path])
        _shape(scene, {"schema", "synthetic", "modelRevision", "unit", "frame", "elements"}, "inspection.scene")
        require(scene["schema"] == "edwall.inspection.scene.v1" and scene["synthetic"] is True
                and _text(scene["modelRevision"]) and scene["modelRevision"] == data["modelRevision"]
                and scene["unit"] == "m" and scene["frame"] == "viewer"
                and type(scene["elements"]) is list and len(scene["elements"]) <= 2000,
                "inspection.scene", "matching model revision and coordinate frame", "STALE_REVISION")
        by_id = {}
        for item in scene["elements"]:
            _shape(item, {"elementId", "sourceCode", "triangles", "min", "max"}, "inspection.element")
            require(_text(item["elementId"]) and item["elementId"] not in by_id and _text(item["sourceCode"])
                    and type(item["triangles"]) is int and item["triangles"] > 0
                    and all(type(item[k]) is list and len(item[k]) == 3
                            and all(type(n) in (int, float) and abs(n) < 1e12 and math.isfinite(n)
                                    for n in item[k]) for k in ("min", "max"))
                    and all(a < b for a, b in zip(item["min"], item["max"])),
                    "inspection.element", "unique solid with finite extents")
            by_id[item["elementId"]] = item
        geometry = {r["classId"]: r for r in report["geometry"]}
        assets = {a["objectId"]: a for a in report["assets"]}
        expected = {k for k, a in assets.items() if geometry[a["classId"]]["state"] == "required"}
        seen, elements = set(), set()
        for row in data["objects"]:
            _shape(row, {"objectId", "revision", "instance", "site", "position", "elementId",
                         "status", "evidenceId"}, "inspection.binding")
            key = row["objectId"]
            require(_text(key) and key in expected and key not in seen and _text(row["elementId"])
                    and row["elementId"] not in elements and row["status"] == "confirmed"
                    and by_id.get(row["elementId"], {}).get("sourceCode") == assets[key]["sourceCode"]
                    and _text(row["evidenceId"]) and all(row[k] == assets[key][k] for k in
                        ("site", "position", "instance", "revision")), "inspection.binding", "confirmed object revision")
            seen.add(key)
            elements.add(row["elementId"])
        require(expected == seen and elements == by_id.keys()
                and data["checks"] == [dict(objectId=k, status="passed") for k in sorted(expected)],
                "inspection.geometry", "one confirmed binding and check per required object", "STATE_CONFLICT")
        positions = [Position((key, obj["revision"]), "modelLinks",
                         {"required": "required", "notApplicable": "not-applicable"}.get(
                             geometry[obj["classId"]]["state"], "unknown"), key in seen,
                         geometry[obj["classId"]]["reason"]) for key, obj in assets.items()]
        return positions, dict(revision=scene["modelRevision"], sha256=snapshot["sha256"],
                               bindings=data["objects"], elements=scene["elements"], frame="viewer", unit="m")
