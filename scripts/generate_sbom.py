#!/usr/bin/env python3
"""Generate an offline CycloneDX-style SBOM and license summary for Handover (EW-08 metadata)."""
from ast import Import, ImportFrom, parse, walk
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata as md
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DEV_NAMES = ("pytest", "pluggy", "iniconfig", "packaging", "pygments", "colorama")
TEST_DEPENDENCIES = ("pytest", "pluggy", "iniconfig", "packaging", "pygments", "colorama")


def git_candidates():
    out = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "--cached", "--others", "--exclude-standard"], text=True)
    return sorted(x for x in out.splitlines() if x and x not in ("SBOM.json", "LICENSES.md"))


def sha256_file(path):
    return sha256(Path(path).read_bytes()).hexdigest()


BINARY_SUFFIXES = frozenset({
    ".png", ".gif", ".jpg", ".jpeg", ".webp", ".ico", ".zip", ".gz", ".tar",
    ".pdf", ".woff", ".woff2", ".ttf", ".otf", ".sqlite", ".db", ".bin",
})


def is_binary_path(relative_path):
    return Path(relative_path).suffix.lower() in BINARY_SUFFIXES


def canonical_lf(data):
    """Stable text source hash input: CRLF or lone CR become LF, independent of checkout EOL."""
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def canonical_bytes(relative_path, raw):
    """Hash binary files as exact raw bytes; normalize EOL to LF only for text files."""
    if is_binary_path(relative_path):
        return raw
    return canonical_lf(raw)


def source_record(relative_path):
    raw = (ROOT / relative_path).read_bytes()
    data = canonical_bytes(relative_path, raw)
    return {"path": str(relative_path).replace("\\", "/"), "bytes": len(data), "sha256": sha256(data).hexdigest()}


def normalized_license(name, dist):
    meta = dist.metadata
    expression = meta.get("License-Expression")
    if expression:
        return expression.strip(), "metadata License-Expression"
    # colorama 0.4.6 publishes only the generic BSD classifier; its local LICENSE.txt has the 3-clause text.
    if name == "colorama":
        license_file = next((f for f in dist.files or [] if str(f).lower().endswith("license.txt")), None)
        if license_file is not None:
            text = dist.locate_file(license_file).read_text(encoding="utf-8", errors="replace")
            if "Neither the name of the copyright holders" in text and "Redistribution and use in source and binary forms" in text:
                return "BSD-3-Clause", "local licenses/LICENSE.txt three-clause text plus BSD classifier"
        return "BSD (unverified clause)", "generic classifier only"
    raw = meta.get("License")
    if raw and len(raw) < 200 and "\n" not in raw:
        return raw.strip(), "metadata License"
    classifiers = meta.get_all("Classifier") or []
    known = {"License :: OSI Approved :: MIT License": "MIT"}
    for classifier in classifiers:
        if classifier in known:
            return known[classifier], "metadata License classifier"
    return "NOASSERTION", "no usable local license metadata"


def component(name, dist):
    meta = dist.metadata
    files = list(dist.files or [])
    metadata_file = next((f for f in files if f.name == "METADATA" and str(f).endswith("dist-info/METADATA")), None)
    license_files = [f for f in files if ("LICENSE" in f.name.upper() or "COPYING" in f.name.upper() or "NOTICE" in f.name.upper()) and "dist-info" in str(f)]
    meta_path = Path(dist.locate_file(metadata_file)) if metadata_file is not None else None
    lic_entries = [{"path": f.as_posix().split("dist-info/", 1)[-1], "sha256": sha256_file(dist.locate_file(f))} for f in license_files]
    norm, basis = normalized_license(name, dist)
    ref = "pkg:pypi/" + name.lower() + "@" + dist.version
    return {"bom-ref": ref, "type": "library", "name": name, "version": dist.version, "scope": "development-test",
            "purl": ref, "licenses": [{"expression": norm}], "license": norm, "licenseBasis": basis,
            "source": {"kind": "local-installed-distribution", "networkUsed": False, "metadataFile": metadata_file.as_posix() if metadata_file is not None else None,
                       "metadataSha256": sha256(meta_path.read_bytes()).hexdigest() if meta_path is not None else None,
                       "licenseFiles": lic_entries},
            "hashes": [{"alg": "SHA-256", "content": sha256(meta_path.read_bytes()).hexdigest() if meta_path is not None else None}],
            "distributionIntegrity": "local dist metadata only; no upstream wheel/signature/index hash verified",
            "requiresDist": list(meta.get_all("Requires-Dist") or [])}


def main():
    files = git_candidates()
    imports = set()
    for p in sorted((ROOT / "src/handover").glob("*.py")):
        tree = parse(p.read_text(encoding="utf-8"))
        for node in walk(tree):
            if isinstance(node, Import): imports.update(x.name.split(".")[0] for x in node.names)
            elif isinstance(node, ImportFrom) and node.level == 0 and node.module: imports.add(node.module.split(".")[0])
    nonstd = sorted(imports - set(sys.stdlib_module_names))
    components = []
    for name in DEV_NAMES:
        try:
            components.append(component(name, md.distribution(name)))
        except md.PackageNotFoundError:
            pass
    refs = {c["name"]: c["bom-ref"] for c in components}
    graph = []
    for c in components:
        deps = []
        # Declared direct test deps for the local Windows / Python 3.14 environment; optional extras excluded.
        if c["name"] == "pytest":
            deps = [refs[n] for n in ("pluggy", "iniconfig", "packaging", "pygments", "colorama") if n in refs]
        graph.append({"ref": c["bom-ref"], "dependsOn": deps})
    sbom = {"bomFormat": "CycloneDX-inspired", "specVersion": "1.5", "serialNumber": "ew08-handover-local-sbom-3",
            "version": 3, "metadata": {"timestamp": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
              "component": {"type": "application", "name": "EDWall Handover", "version": "0.6.0-ew06-release",
                            "bom-ref": "pkg:generic/edwall-handover@0.6.0-ew06-release", "license": "Apache-2.0"},
              "tools": ["scripts/generate_sbom.py (stdlib only, no network)"]},
            "dependencies": {"runtime": {"python": ">=3.10", "externalPackages": [], "standardLibraryOnly": True,
                "sourceImportNonStdlibNames": nonstd,
                "note": "edwall_contracts/tectum are bundled into the built Server archive from the pinned local CT-3 source; they are not present in this tracked source tree and are not included in this source SBOM."},
                "developmentTest": [c["name"] + "==" + c["version"] for c in components],
                "graph": graph,
                "transitiveLimits": "Closure covers pytest and its declared installed test dependencies on this local Windows/Python 3.14 environment. Optional extras and non-installed platforms are not exhaustive. No upstream wheel/index integrity was checked."},
            "components": components,
            "sourceFilesHash": {"algorithm": "sha256", "canonicalization": "LF for text files (CRLF and lone CR normalized to LF); raw bytes for binary assets (.png, .gif, .jpg, .webp, .zip, .ico, etc.)", "note": "Stable across Git LF checkouts, CRLF working trees and platforms; equals Git blob bytes for tracked LF-normalized text files and exact raw bytes for binaries."},
            "sourceFiles": [source_record(p) for p in files],
            "knownGaps": ["No upstream index/wheel/signature hash verified (offline).", "CT-3 bundled edwall_contracts/tectum source is outside this tracked source tree and absent from this SBOM; full built Server bundle closure needs a separate CT-3 license inventory.", "No vulnerability database consulted.", "Colorama normalized from its local BSD 3-clause LICENSE text because metadata exposes only a generic BSD classifier."],
            "licenseSummaryFile": "LICENSES.md",
            "boundary": "Offline local inventory. No network/license database. Not a legal or vulnerability certification; no clean-license claim."}
    (ROOT/"SBOM.json").write_text(json.dumps(sbom, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    lines = ["# License summary — Handover (EW-08 local candidate)", "",
             "First-party source in this repository: Apache-2.0 (LICENSE, NOTICE). Legacy Tectum Impact import (legacy/impact-1.2) is historical training material included unchanged for regression tests; it is not relicensed here — review original terms before external publication.", "",
             "Runtime: Python standard library only. No external runtime packages are declared.", "",
             "Development/test runners observed locally (not runtime dependencies):", ""]
    for c in components:
        lines.append(f"- {c['name']} {c['version']} — {c['license']} — basis: {c['licenseBasis']}")
    lines += ["", "The non-stdlib import names in source are edwall_contracts and tectum; these are supplied only to the built Server archive from the pinned local CT-3 source, not to the tracked source tree or its clean-copy tests.", "",
              "Known gaps: local metadata only, no upstream wheel/signature verification, no CT-3 bundled-code license inventory, no network/license database or legal review. Not a clean-license claim."]
    (ROOT/"LICENSES.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(json.dumps({"schema":"ew08-handover-sbom-3","sourceFiles":len(files),"devComponents":len(components),"nonStdlibImports":nonstd,"sbomSha256":sha256((ROOT/'SBOM.json').read_bytes()).hexdigest()}))

if __name__ == "__main__": main()
