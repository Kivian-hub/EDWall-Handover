#!/usr/bin/env python3
"""Small stdlib-only repository metadata/link/template check for Handover (EW-08)."""
from pathlib import Path
import json
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ["README.md", "LICENSE", "NOTICE", "CHANGELOG.md", "RELEASE-NOTES.md", "CONTRIBUTING.md",
            "SECURITY.md", "CODE_OF_CONDUCT.md", "SUPPORT.md", "MAINTAINERS.md", ".github/CODEOWNERS",
            ".github/PULL_REQUEST_TEMPLATE.md", ".github/ISSUE_TEMPLATE/bug_report.yml",
            ".github/ISSUE_TEMPLATE/feature_request.yml", ".github/ISSUE_TEMPLATE/config.yml",
            ".github/workflows/ci.yml", "SBOM.json", "LICENSES.md"]
LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def main():
    errors = []
    for name in REQUIRED:
        if not (ROOT / name).is_file():
            errors.append("missing required file: " + name)
    for path in [ROOT / n for n in REQUIRED if n.endswith(".json")]:
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except Exception as error:
            errors.append(f"invalid JSON {path.name}: {error}")
    docs = [ROOT / n for n in ("README.md", "CONTRIBUTING.md", "SECURITY.md", "SUPPORT.md", "CODE_OF_CONDUCT.md", "MAINTAINERS.md", "RELEASE-NOTES.md", "CHANGELOG.md")]
    docs += list((ROOT / "docs").glob("*.md"))
    docs += [ROOT / ".github/CODEOWNERS", ROOT / ".github/PULL_REQUEST_TEMPLATE.md", ROOT / ".github/ISSUE_TEMPLATE/bug_report.yml", ROOT / ".github/ISSUE_TEMPLATE/feature_request.yml"]
    for doc in docs:
        if not doc.is_file():
            continue
        text = doc.read_text(encoding="utf-8")
        if "\t" in text:
            errors.append(f"tab character in {doc.relative_to(ROOT)}")
        if doc.suffix == ".md":
            for target in LINK.findall(text):
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                clean = target.split("#", 1)[0].split("?", 1)[0]
                if clean and not (doc.parent / clean).exists():
                    errors.append(f"broken relative link {target} in {doc.relative_to(ROOT)}")
    for name in (".github/ISSUE_TEMPLATE/bug_report.yml", ".github/ISSUE_TEMPLATE/feature_request.yml"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for key in ("name:", "description:", "body:", "type: textarea", "validations:"):
            if key not in text:
                errors.append(f"{name}: missing {key}")
    for svg in sorted((ROOT / "docs").rglob("*.svg")):
        try:
            ET.fromstring(svg.read_text(encoding="utf-8"))
        except ET.ParseError as error:
            errors.append(f"invalid SVG XML {svg.relative_to(ROOT)}: {error}")
    print(json.dumps({"schema": "ew08-handover-repo-check-1", "ok": not errors, "checkedFiles": len(REQUIRED), "errors": errors, "yamlParser": "not available locally; issue forms checked structurally only"}))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
