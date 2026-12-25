"""Build a self-contained source bundle of the local Handover Server rehearsal."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .server_local import HOST, PERMISSIONS, TRANSFER_PERMISSIONS, TRANSFER_ROUTES, VERSION


ROOT = Path(__file__).resolve().parents[2]
CT3_ARCHIVE = (ROOT / ".local/checks/ho1-ct3-stage/pinned/edwall-contracts-ct3-0.1.0.zip")
CT3_SHA256 = "4f6b276b701b814a44e58d1d64f4bd37289d320bed5ce82db949097e37dc0656"
SOURCES = (
    "server_local.py", "decision_entry.py", "decision_server.py", "decision_store.py",
    "decisions.py", "intake.py", "readiness.py", "register.py", "portable/tokens.css",
    "server_transfer.py", "server_receive.py", "server_delivery.py", "exchange_out.py", "staging.py",
    "activation.py", "collaboration.py",
    "auth.py", "dispatch.py", "build_pair.py", "ui_theme.py",
)
FIXTURES = ("e04.json", "e16.json", "e17.json")
USAGE = """# EDWall Handover · Local Server rehearsal

Extract this archive into an empty local directory. From that directory run:

    python -B -m handover.server_local serve --data-dir ./local-state --principal reviewer

The first output line gives the bound loopback origin and the relative form and
decision paths. Press Ctrl+C to stop. Omit the principal to start anonymously.
The operator pins a synthetic identity for this process. The listener is
restricted to IPv4 loopback. Use only the included synthetic data.

Inspect the bundled rehearsal inputs before startup:

    python -B -m handover.server_local validate-inputs fixtures/ho-1-pre/e04.json fixtures/ho-1-pre/e16.json fixtures/ho-1-pre/e17.json

To rehearse CT-3 staging and activation with the bundled synthetic E17 packets:

    python -B -m handover.server_local serve --data-dir ./ct3-state --ct3-rehearsal --principal publisher

Use the paths reported by startup in ct3Rehearsal. Each operation is a JSON
POST. Restart with observer for status/preview or activator for activation, using
the same data directory. See MODULE.json for the exact request fields.

See MODULE.json for capabilities and gaps. Keep the extracted package separate
from the SQLite state. Untrusted applications on the same host can reach the
local listener. Cookie authentication is available as a local training mode:

    python -B -m handover.server_local auth-add --auth-db ./auth.sqlite --username reviewer --password "at-least-8-chars" --role reviewer
    python -B -m handover.server_local serve --data-dir ./local-state --auth-db ./auth.sqlite

Then open /login in the browser (or POST the username/password form). The session
cookie is HttpOnly; capabilities are re-read on every request. --auth-db cannot be
combined with --identities-file. To enable the registered synthetic receiver,
pass --receive-policy with an operator-controlled handover-local-receive/1 policy.
The startup descriptor lists the enabled paths and policy digest. Production
exchange requires an approved publication profile and supported identity service.
"""


def build(output):
    files = {"handover/" + name: (ROOT / "src/handover" / name).read_bytes() for name in SOURCES}
    files.update({"fixtures/ho-1-pre/" + name: (ROOT / "fixtures/ho-1-pre" / name).read_bytes()
                  for name in FIXTURES})
    scenario = "fixtures/ct3-server/packets.json"
    files[scenario] = (ROOT / scenario).read_bytes()
    if sha256(CT3_ARCHIVE.read_bytes()).hexdigest() != CT3_SHA256:
        raise ValueError("CT-3 source archive digest mismatch.")
    with ZipFile(CT3_ARCHIVE) as archive:
        for name in archive.namelist():
            if not name.endswith("/") and name.startswith(("src/edwall_contracts/", "src/tectum/")):
                files[name.removeprefix("src/")] = archive.read(name)
    files["README.md"] = USAGE.encode("utf-8")
    files["REGISTERED-RECEIVE.md"] = (ROOT / "docs/REGISTERED-RECEIVE.md").read_bytes()
    manifest = {
        "moduleId": "handover", "edition": "Server", "version": VERSION,
        "status": "synthetic-local-rehearsal", "registeredReceiver": False,
        "dependencies": {"python": ">=3.10", "testedPython": "3.14.7", "externalPackages": [],
                         "bundled": {"CT-3": {"version": "0.1.0", "sourceArchiveSha256": CT3_SHA256}},
                         "storage": "SQLite via Python standard library"},
        "launch": ["python", "-B", "-m", "handover.server_local", "serve",
                   "--data-dir", "./local-state"], "bind": HOST,
        "permissions": {"identitySource": "pinned training principal; training-only identities-file (X-EW05-Principal); or --auth-db PBKDF2 users with HttpOnly session cookies and capability ACL re-read per request",
                        "authModes": ["pinned-training", "identities-file-training", "auth-db-session"],
                        "default": "anonymous", "roles": {
                            role: sorted(permissions) for role, permissions in PERMISSIONS.items()
                        }},
        "operations": [
            {"name": "history", "method": "GET", "path": "startup.decisions"},
            {"name": "decision", "method": "POST", "path": "startup.decisions"},
            {"name": "decision-form", "method": "GET/POST", "path": "startup.form"},
            {"name": "validate-rehearsal-inputs", "command": "validate-inputs",
             "path": "CLI", "inputFormat": "handover-rehearsal/1"},
            {"name": "collaboration-workspace", "method": "GET", "path": "/collab"},
            {"name": "attachments", "method": "GET/POST", "path": "/collab/attachments"},
            {"name": "background-jobs", "method": "GET/POST", "path": "/collab/jobs"},
            {"name": "withdraw", "method": "POST", "path": "/collab/withdraw", "capability": "withdraw"},
            {"name": "login", "method": "GET/POST", "path": "/login"},
            {"name": "logout", "method": "GET", "path": "/logout"},
            {"name": "auth-add", "command": "auth-add", "path": "CLI"},
        ],
        "receive": {"available": False, "productionFormats": [], "reason":
                    "Production publications and an approved receive profile are pending."},
        "registeredSyntheticReceive": {
            "enabledByDefault": False, "flag": "--receive-policy", "requires": "--auth-db",
            "policySchema": "handover-local-receive/1", "descriptor": "startup.registeredReceive",
            "paths": ["/receive", "/receive/status", "/receive/preview", "/receive/activate"],
        },
        "registeredSyntheticDelivery": {
            "enabledByDefault": False, "flag": "--delivery-plan",
            "requires": ["--receive-policy", "--auth-db"], "planSchema": "handover-local-delivery/1",
            "paths": ["/delivery", "/delivery/customer", "/delivery/issue", "/delivery/package", "/delivery/response"],
        },
        "ct3Rehearsal": {
            "mode": "bundled-synthetic-only", "enabledByDefault": False, "flag": "--ct3-rehearsal",
            "identitySource": "operator-pinned synthetic principal at process startup",
            "roles": {role: sorted(permissions) for role, permissions in TRANSFER_PERMISSIONS.items()},
            "storage": "ct3-rehearsal.sqlite", "fixture": scenario, "candidateRevisions": ["R1", "R2"],
            "operations": {
                action: {"method": "POST", "path": path, "fields": ["revision", "transferId", *{
                    "stage": ["requestId"],
                    "activate": ["expectedGeneration", "requestId", "idempotencyKey"],
                }.get(action, [])]}
                for path, action in TRANSFER_ROUTES.items()
            },
        },
        "files": {name: {"bytes": len(data), "sha256": sha256(data).hexdigest()}
                  for name, data in sorted(files.items())},
    }
    files["MODULE.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / ".local/server-bundle" / VERSION / "Handover-Server.zip")
    output = parser.parse_args().output
    build(output)
    print(output.resolve())


if __name__ == "__main__":
    main()
