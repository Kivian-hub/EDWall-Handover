"""Build the standalone register, passport and local review workspace."""

import argparse
import json
import re
from pathlib import Path

from .decision_store import DecisionStore
from .demo_decisions import attach_demo_decisions
from .register import materialize_register


ROOT = Path(__file__).resolve().parents[2]
ASSETS = Path(__file__).with_name("portable")


def demo_snapshots():
    fixtures = ROOT / "fixtures"
    initial = fixtures / "ho-1-pre"
    standard = (initial / "e04.json").read_bytes()
    snapshots = []
    for folder, date in ((fixtures / "register-prototype", "2026-02-01"),
                         (initial, "2026-01-01")):
        snapshot = materialize_register(standard, (folder / "e16.json").read_bytes(),
                                        (folder / "e17.json").read_bytes())
        snapshots.append({**snapshot, "effectiveOn": date})
    return snapshots


def render_prototype(snapshots):
    data = json.dumps(snapshots, separators=(",", ":")).replace("<", r"\u003c")
    template = (ASSETS / "prototype.html").read_text(encoding="utf-8")
    template = template.replace("<!--CASE-->", (ASSETS / "case_panel.html").read_text(encoding="utf-8"))
    version, = re.findall(r'^version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"\s*$',
                          (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.MULTILINE)
    template = template.replace("<!--VERSION-->", version)
    css = "\n".join((ASSETS / name).read_text(encoding="utf-8")
                    for name in ("tokens.css", "prototype.css", "audit.css", "case.css"))
    script = "\n".join((ASSETS / name).read_text(encoding="utf-8")
                       for name in ("audit_boot.js", "translations.js", "audit_translations.js", "case_translations.js",
                                    "readiness.js", "prototype.js", "document-register.js", "pdf-reader.js", "offline-ocr.js",
                                    "pdf-review.js", "register_bridge.js", "case_book.js", "case_exchange.js",
                                    "audit_packet.js", "review_thread.js", "audit_comment.js",
                                    "audit_hub.js", "audit_review.js", "intake_preview.js", "case_ui.js", "audit_transport.js"))
    return template.replace("<!--STYLES-->", css).replace("<!--SCRIPT-->", script).replace(
        "<!--DATA-->", data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".local/prototype/Handover.html")
    parser.add_argument("--decision-db", type=Path, default=ROOT / ".local/prototype/decisions.sqlite")
    args = parser.parse_args()
    output = args.output
    if output.resolve() == args.decision_db.resolve():
        parser.error("HTML output and decision history must use different paths.")
    store = DecisionStore(args.decision_db)
    html = render_prototype([attach_demo_decisions(snapshot, store) for snapshot in demo_snapshots()])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8", newline="\n")
    print(output.resolve())


if __name__ == "__main__":
    main()
