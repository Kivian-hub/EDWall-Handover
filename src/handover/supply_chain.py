"""Check the causal sequence and input digests before authorizing a review."""
from .addressed import is_digest
from .epc_review import timestamp
from .intake import require, exact_text


def check_chain(flow, project, before, after, package):
    order = ("inspect", "refer", "correct", "receive", "recheck", "transfer")
    require(is_digest(before) and is_digest(after) and before != after
            and [r["step"] for r in flow] == list(order), "INCOMPLETE_SET", "correction")
    prior = None
    seen = set()
    for i, row in enumerate(flow):
        at = timestamp(row["at"])
        require(row["project"] == project and row["training"] is True and row["package"] == package
                and exact_text(row["id"]) and row["id"] not in seen and exact_text(row["actor"])
                and is_digest(row["evidenceSha256"]) and row["sourceSha256"] == (before if i < 2 else after)
                and (not prior or at >= timestamp(prior["at"]) and row["parent"] == prior["id"]),
                "HISTORY_MISMATCH", row["step"])
        seen.add(row["id"])
        prior = row
    author = flow[2]["actor"]
    require(all(r["actor"] != author for r in (flow[0], flow[1], flow[3], flow[4], flow[5]))
            and flow[2]["previousSha256"] == before and flow[4]["full"] is True,
            "SELF_APPROVAL", package)
    return flow[-1]["at"]
