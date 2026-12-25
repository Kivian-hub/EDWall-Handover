"""Program/build + data pair snapshots and rollback for Handover Server releases.

A pair records the exact program archive (build) and the data tree together.
restore_pair writes both back and verifies all recorded hashes; this is the
program/build part that the earlier CT-3 data-generation rollback lacked.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil


class PairError(ValueError):
    pass


def sha_file(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def tree_entries(root):
    root = Path(root)
    rows = []
    if root.exists():
        for p in sorted(root.rglob("*")):
            if p.is_file():
                rows.append({"path": p.relative_to(root).as_posix(),
                             "bytes": p.stat().st_size, "sha256": sha_file(p)})
    return rows


def tree_digest(rows):
    raw = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return sha256(raw).hexdigest()


def snapshot_pair(pair_dir, *, program_zip, data_dir, label, created_at=None):
    pair_dir = Path(pair_dir); program_zip = Path(program_zip); data_dir = Path(data_dir)
    pair_dir.mkdir(parents=True, exist_ok=True)
    dst_program = pair_dir / "program.zip"
    dst_data = pair_dir / "data"
    shutil.copyfile(program_zip, dst_program)
    if dst_data.exists(): shutil.rmtree(dst_data)
    if data_dir.exists(): shutil.copytree(data_dir, dst_data)
    entries = tree_entries(dst_data)
    manifest = {"schema": "handover-program-data-pair-1", "label": label,
                "createdAt": (created_at or datetime.now(timezone.utc)).isoformat(),
                "program": {"file": "program.zip", "sha256": sha_file(dst_program),
                            "bytes": dst_program.stat().st_size},
                "data": {"dir": "data", "files": entries, "treeSha256": tree_digest(entries)}}
    (pair_dir / "pair-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def verify_pair(pair_dir):
    pair_dir = Path(pair_dir)
    manifest = json.loads((pair_dir / "pair-manifest.json").read_text(encoding="utf-8"))
    p = pair_dir / manifest["program"]["file"]
    if not p.exists() or sha_file(p) != manifest["program"]["sha256"] or p.stat().st_size != manifest["program"]["bytes"]:
        raise PairError("program artifact hash mismatch")
    actual = tree_entries(pair_dir / manifest["data"]["dir"])
    if actual != manifest["data"]["files"] or tree_digest(actual) != manifest["data"]["treeSha256"]:
        raise PairError("data tree hash mismatch")
    return manifest


def restore_pair(pair_dir, *, target_program, target_data):
    """Restore both sides of a recorded pair. Caller decides the destination paths."""
    pair_dir = Path(pair_dir); target_program = Path(target_program); target_data = Path(target_data)
    manifest = verify_pair(pair_dir)
    target_program.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pair_dir / "program.zip", target_program)
    if target_data.exists(): shutil.rmtree(target_data)
    shutil.copytree(pair_dir / "data", target_data)
    if sha_file(target_program) != manifest["program"]["sha256"] or tree_digest(tree_entries(target_data)) != manifest["data"]["treeSha256"]:
        raise PairError("restored pair hash mismatch")
    return manifest
