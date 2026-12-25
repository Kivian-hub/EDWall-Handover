#!/usr/bin/env python3
"""Bounded deterministic offline fuzz for Handover's primary byte and HTTP-field parsers.

Usage: PYTHONPATH=src python -B scripts/fuzz_handover.py [iterations-per-target]
EW-08 extended run: 5000 per target (20,000 total). No network or external modules.
Findings must be empty for the gate to exit 0. This is a bounded smoke, not proof.
"""
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from handover.collaboration import CollabApplication
from handover.decision_server import read_submission
from handover.intake import IntakeError, validate_inputs

SEED = 20261225


def mutate(data, rng):
    b = bytearray(data)
    if not b:
        b.extend(rng.randbytes(rng.randint(0, 16)))
    op = rng.randrange(7)
    if op == 0 and b:
        b[rng.randrange(len(b))] ^= 1 << rng.randrange(8)
    elif op == 1 and len(b) > 1:
        del b[rng.randrange(len(b)):]
    elif op == 2:
        b.extend(rng.randbytes(rng.randint(1, 24)))
    elif op == 3 and b:
        b[rng.randrange(len(b))] = rng.choice([0, 0x7b, 0x7d, 0x22, 0xff])
    elif op == 4 and len(b) > 2:
        i = rng.randrange(len(b) - 1); b[i], b[i + 1] = b[i + 1], b[i]
    elif op == 5:
        b = bytearray(rng.randbytes(rng.randint(0, 64)))
    else:
        needle = rng.choice([b'"synthetic":true', b'"flow":"E16"', b'"value":0', b'"action":"full"', b'null', b'1' * rng.randint(1, 32)])
        if needle in b: b.replace(needle, needle.upper() if rng.random() < .5 else needle.replace(b':', b' ' * rng.randint(1, 3)))
    return bytes(b)


def wsgi_env(raw):
    return {"CONTENT_LENGTH": str(len(raw)), "wsgi.input": BytesIO(raw)}


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    rng = random.Random(SEED); start = time.perf_counter(); findings = []
    fixture_bytes = [(ROOT / "fixtures/ho-1-pre" / (f + ".json")).read_bytes() for f in ("e04", "e16", "e17")]
    valid_submission = json.dumps({"decisionId": "FUZZ-D-01", "action": "full"}).encode()
    valid_json = json.dumps({"schema": "ew05-handover-collab-export-1", "items": [1, 2, 3], "nested": {"x": True}}).encode()
    valid_form = b"decisionId=FUZZ-D-01&reason=synthetic+reason&withdrawalId=W-1"

    intake = {"iterations": 0, "accepted": 0, "rejectedExpected": 0, "unexpected": []}
    for i in range(limit):
        mutated = [mutate(x, rng) for x in fixture_bytes]
        intake["iterations"] += 1
        try:
            validate_inputs(*mutated); intake["accepted"] += 1
        except IntakeError:
            intake["rejectedExpected"] += 1
        except Exception as error:
            finding = {"target": "validate_inputs", "iteration": i, "type": type(error).__name__, "message": str(error)[:200]}
            intake["unexpected"].append(finding); findings.append(finding)
    submission = {"iterations": 0, "accepted": 0, "rejectedExpected": 0, "unexpected": []}
    for i in range(limit):
        raw = mutate(valid_submission, rng) if i else valid_submission
        submission["iterations"] += 1
        try:
            read_submission(wsgi_env(raw)); submission["accepted"] += 1
        except ValueError:
            submission["rejectedExpected"] += 1
        except Exception as error:
            finding = {"target": "read_submission", "iteration": i, "type": type(error).__name__, "message": str(error)[:200]}
            submission["unexpected"].append(finding); findings.append(finding)
    collab_json = {"iterations": 0, "accepted": 0, "rejectedExpected": 0, "unexpected": []}
    for i in range(limit):
        raw = mutate(valid_json, rng) if i else valid_json
        collab_json["iterations"] += 1
        try:
            parsed = CollabApplication.read_json(wsgi_env(raw))
            collab_json["accepted" if isinstance(parsed, dict) else "rejectedExpected"] += 1
        except Exception as error:
            finding = {"target": "CollabApplication.read_json", "iteration": i, "type": type(error).__name__, "message": str(error)[:200]}
            collab_json["unexpected"].append(finding); findings.append(finding)
    collab_form = {"iterations": 0, "accepted": 0, "rejectedExpected": 0, "unexpected": []}
    for i in range(limit):
        raw = mutate(valid_form, rng) if i else valid_form
        collab_form["iterations"] += 1
        try:
            parsed = CollabApplication.read_form(wsgi_env(raw))
            collab_form["accepted" if isinstance(parsed, dict) else "rejectedExpected"] += 1
        except Exception as error:
            finding = {"target": "CollabApplication.read_form", "iteration": i, "type": type(error).__name__, "message": str(error)[:200]}
            collab_form["unexpected"].append(finding); findings.append(finding)
    targets = {"validate_inputs": intake, "read_submission": submission,
               "CollabApplication.read_json": collab_json, "CollabApplication.read_form": collab_form}
    result = {"schema": "ew08-handover-fuzz-extended-1", "at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
              "seed": SEED, "limitPerTarget": limit, "corpusSha256": sha256(b"".join(fixture_bytes + [valid_submission, valid_json, valid_form])).hexdigest(),
              "iterations": sum(t["iterations"] for t in targets.values()), "targets": targets,
              "findings": findings, "elapsedSeconds": round(time.perf_counter() - start, 3), "network": False,
              "boundary": "bounded local mutation extended smoke, not exhaustive security proof"}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main())
