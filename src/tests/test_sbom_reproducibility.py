"""EW-08 F-01 regression: SBOM source hashes use canonical LF, independent of checkout EOL."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CRLF_EOL_FILES = (
    "LEGACY-MAP.json",
    "legacy/impact-1.2/Tectum-Impact-1.2/04-DECISIONS.md",
    "pytest.ini",
)
LF_SHA256 = {
    "LEGACY-MAP.json": "a4918a53a4d27409c8d2dbc98aa6a1d0fcf6a3457ac95f344bc37855af5fa6a5",
    "legacy/impact-1.2/Tectum-Impact-1.2/04-DECISIONS.md": "c0935e23e55ed7ad1ff7809e2034384a7185d998a0bda73bdc9118712b5b20c8",
    "pytest.ini": "506e0b9c3ea2f410aee865e0f370abab4eea366ec7234e2c88588fd8f693afb1",
}


def _generator():
    spec = importlib.util.spec_from_file_location("handover_sbom_generator_for_test", ROOT / "scripts" / "generate_sbom.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_canonical_lf_hash_is_independent_of_crlf_and_lone_cr():
    generator = _generator()
    lf = b"alpha\nbeta\ngamma\n"
    crlf = b"alpha\r\nbeta\r\ngamma\r\n"
    mixed = b"alpha\r\nbeta\rgamma\r"
    assert generator.canonical_lf(lf) == generator.canonical_lf(crlf) == generator.canonical_lf(mixed) == lf
    assert sha256(generator.canonical_lf(crlf)).hexdigest() == sha256(lf).hexdigest()
    assert generator.canonical_lf(crlf) != crlf


def test_sbom_source_hashes_match_canonical_lf_and_all_candidate_files():
    generator = _generator()
    sbom = json.loads((ROOT / "SBOM.json").read_text(encoding="utf-8"))
    assert sbom["version"] == 3
    assert sbom["sourceFilesHash"]["algorithm"] == "sha256"
    assert "LF" in sbom["sourceFilesHash"]["canonicalization"]
    entries = {entry["path"]: entry for entry in sbom["sourceFiles"]}
    assert len(entries) == len(sbom["sourceFiles"])
    assert set(entries) == set(generator.git_candidates())
    for path, entry in entries.items():
        raw = (ROOT / path).read_bytes()
        canonical = generator.canonical_bytes(path, raw)
        assert entry["bytes"] == len(canonical), path
        assert entry["sha256"] == sha256(canonical).hexdigest(), path
        if not generator.is_binary_path(path) and b"\r\n" in raw:
            # Windows/CRLF worktree must still record the canonical LF digest, never raw CRLF bytes.
            assert entry["sha256"] != sha256(raw).hexdigest(), path
    for path in CRLF_EOL_FILES:
        assert entries[path]["sha256"] == LF_SHA256[path], path
