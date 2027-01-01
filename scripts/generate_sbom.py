#!/usr/bin/env python3
"""Generate an offline CycloneDX-style SBOM and license summary for Handover."""
import argparse
from ast import Import, ImportFrom, parse, walk
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata as md
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DEV_NAMES = ("pytest", "pluggy", "iniconfig", "packaging", "pygments", "colorama")
TEST_DEPENDENCIES = ("pytest", "pluggy", "iniconfig", "packaging", "pygments", "colorama")


def git_candidates():
    # Inventory the working tree, including new files and pending removals.
    def paths(*options):
        listing = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z", *options])
        return set(listing.decode("utf-8").split("\0")) - {""}

    candidates = paths("--cached", "--others", "--exclude-standard") - paths("--deleted")
    return sorted(candidates - {"SBOM.json", "LICENSES.md"})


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


def source_timestamp():
    """Use the packaging epoch or the repository revision instead of the wall clock."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch is None:
        epoch = subprocess.check_output(["git", "log", "-1", "--format=%ct"], cwd=ROOT, text=True).strip()
    return datetime.fromtimestamp(int(epoch), timezone.utc).isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check sources, runtime and recorded licenses without writing.")
    args = parser.parse_args()
    files = git_candidates()
    imports = set()
    for p in sorted((ROOT / "src/handover").rglob("*.py")):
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
            "version": 3, "metadata": {"timestamp": source_timestamp(),
              "component": {"type": "application", "name": "EDWall Handover", "version": "0.6.5",
                            "bom-ref": "pkg:generic/edwall-handover@0.6.5", "license": "Apache-2.0"},
              "tools": ["scripts/generate_sbom.py (stdlib only, no network)"]},
            "dependencies": {"runtime": {"python": ">=3.10", "externalPackages": [], "standardLibraryOnly": True,
                "optionalPackages": [],
                "sourceImportNonStdlibNames": nonstd,
                "note": "The local review uses the standard library. Transfer, inspection and delivery checks are included in the Server archive."},
                "developmentTest": [c["name"] + "==" + c["version"] for c in components],
                "graph": graph,
                "transitiveLimits": "Closure covers pytest and its declared installed test dependencies on the local build environment. Optional extras and non-installed platforms are not exhaustive. No upstream wheel/index integrity was checked."},
            "components": components,
            "browserRuntime": [{"name":"PDF.js", "version":"6.5.438","supplier":"Mozilla Foundation",
                                "license":"Apache-2.0","file":"src/handover/portable/pdf-reader.js"},
                               {"name":"Tesseract.js-core","version":"7.0.0","license":"Apache-2.0",
                                "file":"src/handover/portable/offline-ocr.js"},
                               {"name":"English and Russian trained data packages","version":"1.0.0",
                                "license":"MIT","file":"src/handover/portable/offline-ocr.js"}],
            "sourceFilesHash": {"algorithm": "sha256", "canonicalization": "LF for text files (CRLF and lone CR normalized to LF); raw bytes for binary assets (.png, .gif, .jpg, .webp, .zip, .ico, etc.)", "note": "Stable across Git LF checkouts, CRLF working trees and platforms; equals Git blob bytes for tracked LF-normalized text files and exact raw bytes for binaries."},
            "sourceFiles": [source_record(p) for p in files],
            "knownGaps": ["No upstream index/wheel/signature hash verified (offline).", "No vulnerability database consulted.", "Colorama normalized from its local BSD 3-clause LICENSE text because metadata exposes only a generic BSD classifier."],
            "licenseSummaryFile": "LICENSES.md",
            "boundary": "Offline local inventory. No network/license database. Not a legal or vulnerability certification; no clean-license claim."}
    if args.check:
        # The builder and checker need not have the same OS or test packages.
        recorded = json.loads((ROOT/"SBOM.json").read_bytes())
        for key in ("browserRuntime", "sourceFilesHash", "sourceFiles"):
            if recorded.get(key) != sbom[key]:
                raise SystemExit("Inventory mismatch in " + key)
        if (recorded["dependencies"]["runtime"] != sbom["dependencies"]["runtime"]
                or recorded["metadata"]["component"] != sbom["metadata"]["component"]):
            raise SystemExit("Runtime inventory mismatch")
        components = recorded["components"]
    lines = ["# License summary — Handover", "",
             "First-party source in this repository: Apache-2.0 (LICENSE, NOTICE). The source tree includes selected, unmodified Tectum Impact examples (legacy/impact-1.2) for regression tests; it is not relicensed here — review original terms before external publication.", "",
             "Local review uses the Python standard library. The Server includes transfer, inspection and delivery checks.", "",
             "Browser runtime: PDF.js 6.5.438, Mozilla Foundation, Apache-2.0. Offline OCR uses Tesseract.js-core 7.0.0 (Apache-2.0) with English and Russian data packages (MIT). See NOTICE.", "",
             "Development/test runners observed locally (not runtime dependencies):", ""]
    for c in components:
        lines.append(f"- {c['name']} {c['version']} — {c['license']} — basis: {c['licenseBasis']}")
    lines += ["", "The Server includes the exchange code in handover/_wire under Apache-2.0.", "",
              "Known gaps: local metadata only, no upstream wheel/signature verification, no network/license database or legal review. Not a clean-license claim."]
    licenses = "\n".join(lines)+"\n"
    if args.check:
        if (ROOT/"LICENSES.md").read_text(encoding="utf-8") != licenses:
            raise SystemExit("License summary mismatch")
    else:
        (ROOT/"SBOM.json").write_text(json.dumps(sbom, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        (ROOT/"LICENSES.md").write_text(licenses, encoding="utf-8")
    print(json.dumps({"schema":"ew08-handover-sbom-3","sourceFiles":len(files),"devComponents":len(components),"nonStdlibImports":nonstd,"sbomSha256":sha256((ROOT/'SBOM.json').read_bytes()).hexdigest()}))

if __name__ == "__main__": main()
