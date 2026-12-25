# EDWall · Handover

Local training-structural source candidate for the EDWall Handover workspace: engineering register, equipment passports, decisions, collaboration and a synthetic final Server rehearsal.

> **Status:** Post-EW-08 local candidate preparation (extends 0.6.0 with registered E20/E21/E30 delivery and authenticated E21 recipient form). Synthetic training data only. This repository is not a publication and does not claim product acceptance. See [RELEASE-NOTES.md](RELEASE-NOTES.md) and [SECURITY.md](SECURITY.md).

## What is here

- `src/handover/` — Python standard-library code for register assembly, intake validation, readiness, decisions, Server (WSGI), collaboration, withdrawal protocol, local cookie auth and build tooling.
- `src/tests/` — pytest suite (70 tests passing in the current local candidate, including EW-08 security regressions, SBOM cross-EOL reproducibility, and registered E20/E21/E30 delivery tests).
- `scripts/fuzz_handover.py`, `scripts/generate_sbom.py` — offline bounded parser fuzz and SBOM tools.
- [SBOM.json](SBOM.json), [LICENSES.md](LICENSES.md), [docs/THREAT-MODEL-HANDOVER.md](docs/THREAT-MODEL-HANDOVER.md), [docs/CLAIMS-MATRIX-HANDOVER.md](docs/CLAIMS-MATRIX-HANDOVER.md) — local security/supply-chain and claims review notes.
- `fixtures/` — synthetic training fixtures and the CT-3 Server rehearsal packets.
- `.github/workflows/ci.yml` — read-only test CI definition with no publishing or deployment steps.
- [CHANGELOG.md](CHANGELOG.md), [RELEASE-NOTES.md](RELEASE-NOTES.md), [SECURITY.md](SECURITY.md), [CONTRIBUTING.md](CONTRIBUTING.md), [NOTICE](NOTICE), [LICENSE](LICENSE), [SUPPORT.md](SUPPORT.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [MAINTAINERS.md](MAINTAINERS.md).
- `.github/` — issue forms, pull-request template, CODEOWNERS (local placeholder handle; replace before publication) and read-only CI.

Local-only material is intentionally not in this repository: accepted EW-06 evidence is under `.local/`, delivered archives under `release/`, and internal planning files. The frozen `legacy/impact-1.2` training import and `LEGACY-MAP.json` are tracked to keep the historical regression tests reproducible; they are not relicensed by this repository (see NOTICE).

## Requirements

Python >=3.10 (the candidate was verified on Python 3.14.7). Runtime has no external Python dependencies. Tests use pytest 9.1.1 locally (see requirements-dev.txt); CI installs only pytest.

## Verify

POSIX shell:

```sh
PYTHONPATH=src python -B -m pytest -q src/tests
```

PowerShell:

```powershell
$env:PYTHONPATH = 'src'
python -B -m pytest -q src/tests
```

Expected: 58 passed. A network-independent clean-clone build/CI run of the same suite is documented in the EW-08/F-01 evidence (outside this repository).

## Portable build

Build the single-file Portable register on a local machine:

```sh
PYTHONPATH=src python -B -m handover.build_prototype --output build/Handover.html
```

Open the HTML directly in a browser. It contains only synthetic demo data (HO-SYN-01). The current UI includes EN/RU and light/dark themes, register search, passport, an internal global navigation (Register / Issuance readiness / Passport), and an issuance-readiness preview derived from the embedded demo positions. That preview is not an approved profile assessment.

## Server rehearsal

From this repository root:

```sh
PYTHONPATH=src python -B -m handover.server_local serve --data-dir local-state --principal reviewer
```

The listener is IPv4 loopback only (`127.0.0.1`, OS-assigned port printed in the startup JSON). The pinned `--principal` is a training identity, not authentication. For local cookie sessions:

```sh
PYTHONPATH=src python -B -m handover.server_local auth-add --auth-db auth.sqlite --username reviewer --password 'at-least-8-chars' --role reviewer
PYTHONPATH=src python -B -m handover.server_local serve --data-dir local-state --auth-db auth.sqlite
```

Open `/login` (EN/RU, light/dark) and use the account. `/collab` and the decision-entry form support EN/RU and explicit Auto/Light/Dark themes; `prefers-color-scheme` is followed in Auto. All runtime state stays in the selected data directory.

## Functions

- Register/passport rendering from synthetic snapshot data; EN/RU, light/dark, compact narrow layout.
- Decision evaluation, immutable history, optional `expectedGeneration` compare-and-set, append-only withdrawal and effective history.
- Collaboration workspace: attachments, background jobs, totals, search, export/import.
- Optional local cookie auth with PBKDF2-HMAC-SHA256 passwords, hashed session tokens, HttpOnly SameSite=Lax cookie, capability ACL (read, decide, approve-exception, withdraw, admin) and live grant/revoke.
- Offline build scripts: `handover.build_prototype`, `handover.build_server_bundle`, `handover.build_pair`.
- Optional bundled synthetic CT-3 rehearsal with `--ct3-rehearsal`.
- Optional authenticated [registered receiver](docs/REGISTERED-RECEIVE.md) for pinned synthetic E04, E16 and E17 packages. Enable it with `--receive-policy` and `--auth-db`.
- Synthetic E20 issue, archive download, and E21 response through the same Server with `--delivery-plan`. Register the exact ZIP, completeness assessment, and the three active source publications.

## Limits and non-claims

- Training-structural only: no publication, product acceptance, real import/receive, housing data or production deployment.
- Local authentication is not SSO; no CSRF token beyond the SameSite cookie policy; admin capability has no endpoints. The dispatcher module is not wired to the Server HTTP/UI.
- The profile is a draft; no real E16 publication is claimed. Issue/readiness counts in the Portable demo are derived from the embedded demo positions, not from an approved project profile.
- No physical phone or WCAG certification claim. EW-08 evidence: 12-state ARIA/role/keyboard audit with raw snapshots; Windows UIA tree; Narrator Speech Recap confirmed announcements for Theme, Search and Export controls (targeted, not a full screen-reader journey); computed contrast matrix 108 measurements, 0 threshold failures, min text 5.21:1 and min focus 5.17:1. Residuals: Server has no custom hover styling, no disabled controls present; axe-core unavailable locally. A4 print is not re-claimed by this candidate note.
- Update/rollback evidence is EW-05 lineage 0.3→0.4; no fresh 0.6→0.5 rollback is claimed.
- Accepted EW-06 evidence and delivered archives are not tracked in this candidate. The frozen legacy import is tracked unchanged only for historical regression tests (not relicensed; see NOTICE). Do not use the product with real working data.

## License

Apache License 2.0 — see [LICENSE](LICENSE) and [NOTICE](NOTICE). The chosen license aligns this repository with the EDWall Standard project; confirm ownership and licensing with the project lead before any external publication.
