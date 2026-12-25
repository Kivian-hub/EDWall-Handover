#!/usr/bin/env python3
"""Generate an offline CycloneDX-style SBOM and license summary for Handover (EW-07)."""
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


def git_candidates():
    out = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "--cached", "--others", "--exclude-standard"], text=True)
    return sorted(x for x in out.splitlines() if x and x not in ("SBOM.json", "LICENSES.md"))


def license_of(dist):
    meta = md.metadata(dist)
    return meta.get("License-Expression") or meta.get("License") or next((c for c in meta.get_all("Classifier") or [] if c.startswith("License ::")), "not declared")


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
            components.append({"type": "library", "name": name, "version": md.version(name), "scope": "development-test",
                               "license": license_of(name), "localEnvironment": True})
        except md.PackageNotFoundError: pass
    sbom = {"bomFormat": "CycloneDX-style", "specVersion": "1.5", "serialNumber": "ew07-handover-local-sbom-1",
            "version": 1, "metadata": {"timestamp": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
              "component": {"type": "application", "name": "EDWall Handover", "version": "0.6.0-ew06-release", "license": "Apache-2.0"},
              "tools": ["scripts/generate_sbom.py (stdlib only, no network)"]},
            "dependencies": {"runtime": {"python": ">=3.10", "externalPackages": [], "standardLibraryOnly": True,
                "sourceImportNonStdlibNames": nonstd,
                "note": "edwall_contracts/tectum are bundled into the built Server archive from the pinned local CT-3 source; they are not present in this tracked source tree and are not included in this source SBOM."},
                "developmentTest": [c["name"] + "==" + c["version"] for c in components]},
            "components": components,
            "sourceFiles": [{"path": p, "bytes": (ROOT/p).stat().st_size, "sha256": sha256((ROOT/p).read_bytes()).hexdigest()} for p in files],
            "boundary": "Offline local inventory. No network/license database. Not a legal or vulnerability certification."}
    (ROOT/"SBOM.json").write_text(json.dumps(sbom, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    lines = ["# License summary — Handover (EW-07 local candidate)", "",
             "First-party source in this repository: Apache-2.0 (LICENSE, NOTICE). Legacy Tectum Impact import (legacy/impact-1.2) is historical training material included unchanged for regression tests; it is not relicensed here — review original terms before external publication.", "",
             "Runtime: Python standard library only. No external runtime packages are declared.", "",
             "Development/test runners observed locally (not runtime dependencies):", ""]
    lines += [f"- {c['name']} {c['version']} — {c['license']}" for c in components]
    lines += ["", "The non-stdlib import names in source are edwall_contracts and tectum; these are supplied only to the built Server archive from the pinned local CT-3 source, not to the tracked source tree or its clean-copy tests.", "", "No network, license or vulnerability database was consulted; the VULN note separately records 'not assessed'."]
    (ROOT/"LICENSES.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(json.dumps({"schema":"ew07-handover-sbom-1","sourceFiles":len(files),"devComponents":len(components),"nonStdlibImports":nonstd,"sbomSha256":sha256((ROOT/'SBOM.json').read_bytes()).hexdigest()}))

if __name__ == "__main__": main()
