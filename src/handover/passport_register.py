"""Verified intake projections with effective-dated equipment and a document index."""
from datetime import date
import json

from .addressed import digest, document, is_digest
from .intake import exact_text, require


def day(value):
    try:
        result = date.fromisoformat(value) if exact_text(value) else None
    except ValueError:
        result = None
    require(result and result.isoformat() == value, "INVALID_DATE", "instance")
    return result


def instance_at(instances, position, as_of):
    """An installation interval includes its first day and excludes the removal day."""
    when = day(as_of)
    selected = None
    previous_end = None
    seen = set()
    require(isinstance(instances, list) and instances, "MISSING_INSTANCE", "instance")
    for i, item in enumerate(instances):
        require(isinstance(item, dict) and all(exact_text(item.get(k)) for k in
                ("instanceId", "serial", "equipment", "author", "reason", "from"))
                and all(item.get(k) == position[k] for k in ("project", "objectId", "tag", "classId"))
                and "until" in item and is_digest(item.get("sourceSha256")), "POSITION_MISMATCH", i)
        start = day(item["from"])
        end = day(item["until"]) if item["until"] is not None else None
        require((not i or previous_end and previous_end <= start) and (end is None or end > start)
                and item["instanceId"] not in seen, "INSTANCE_CONFLICT", i)
        if start <= when and (end is None or when < end):
            selected = item
        previous_end = end
        seen.add(item["instanceId"])
    require(selected, "NO_INSTANCE_AT_DATE", as_of)
    return selected


def verified_record(raw, expected):
    require(isinstance(raw, bytes) and digest(raw) == expected, "DIGEST_MISMATCH", "passport")
    preview = document(raw, "passport")
    require(preview.get("format") == "edwall.handover.preview/1" and exact_text(preview.get("payload"))
            and digest(preview["payload"].encode()) == preview.get("sha256"), "INVALID_INPUT", "passport")
    data = document(preview["payload"].encode(), "passport")
    origin = data.get("origin")
    require(isinstance(origin, dict) and isinstance(origin.get("binding"), dict)
            and data.get("project") == origin["binding"].get("projectCode")
            and data.get("installation") == "match" and len(data.get("history", [])) == 6
            and data["history"][-1].get("status") == "accepted", "INCOMPLETE_SET", "passport")
    for flow, key in (("E04", "standard"), ("E16", "audit"), ("E17", "model")):
        pin = origin["references"][flow]
        require(pin["projectId"] == data["standardProjectId"] and is_digest(data.get(key))
                and data[key] == pin["manifestSha256"], "INPUT_MISMATCH", flow)
    return data


def build_register(approved, *, project, local_id, as_of):
    """Call only with the receiver's approved digest and local, scoped inspection records."""
    grouped, index, seen, previews = {}, {}, set(), {}
    for raw, expected, instances, site in approved:
        data = verified_record(raw, expected)
        pos, origin = data["position"], data["origin"]
        require(project == data["project"] and origin["binding"]["localProjectId"] == local_id,
                "PROJECT_MISMATCH", "register")
        key = pos["objectId"], pos["revision"]
        require(key not in seen, "DUPLICATE_POSITION", key)
        seen.add(key)
        item = instance_at(instances, dict(pos, project=project), as_of)
        require(site["project"] == project and site["asOf"] == as_of and site["tag"] == pos["tag"]
                and site["objectId"] == pos["objectId"] and site["equipment"] == item["equipment"]
                and site["design"] == [pos["tag"], *origin["snapshot"]["position"]]
                and site["state"] in ("confirmed", "deviation", "pending")
                and type(site["ready"]) is bool and type(site["eligible"]) is bool
                and site["ready"] == (not site["missing"] and site["state"] == "confirmed")
                and site["eligible"] == (site["ready"] and not site["eamDifferences"]),
                "SITE_MISMATCH", key)
        row = dict(**pos, instance=item["instanceId"], serial=item["serial"], equipment=item["equipment"],
                   asOf=as_of, site=site, snapshotSha256=origin["snapshotSha256"], sourceSha256=expected)
        grouped.setdefault(pos["classId"], []).append(row)
        for field in data["values"]:
            doc = field["document"], field["edition"]
            entry = index.setdefault(doc, dict(number=doc[0], revision=doc[1], sha256=field["sha256"], links=[]))
            require(entry["sha256"] == field["sha256"], "SOURCE_MISMATCH", doc)
            entry["links"].append(dict(objectId=key[0], revision=key[1], slot=field["slot"], page=field["page"]))
        visible = [dict(event, until=None if event["until"] and event["until"] > as_of else event["until"])
                   for event in instances if event["from"] <= as_of]
        data["register"] = dict(asOf=as_of, site=site, instances=visible, activeInstance=item["instanceId"],
                                sourceSha256=expected)
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        previews[key] = dict(format="edwall.handover.preview/1", payload=body, sha256=digest(body.encode()))
    require(seen, "INCOMPLETE_SET", "register")
    return dict(project=project, localProjectId=local_id, asOf=as_of, classes=grouped,
                documents=[index[k] for k in sorted(index)]), previews

