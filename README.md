# EDWall · Handover

Local training-structural source candidate for the EDWall Handover workspace: engineering register, equipment passports, decisions, collaboration and a synthetic final Server rehearsal.

> **Status:** EW-07 local candidate preparation. Synthetic training data only. This repository is not a publication and does not claim product acceptance. See [RELEASE-NOTES.md](RELEASE-NOTES.md) and [SECURITY.md](SECURITY.md).

## What is here

- `src/handover/` — Python standard-library code for register assembly, intake validation, readiness, decisions, Server (WSGI), collaboration, withdrawal protocol, local cookie auth and build tooling.
- `src/tests/` — pytest suite (51 tests in the prepared candidate).
- `scripts/fuzz_handover.py`, `scripts/generate_sbom.py` — offline bounded parser fuzz and SBOM tools.
- [SBOM.json](SBOM.json), [LICENSES.md](LICENSES.md), [docs/THREAT-MODEL-HANDOVER.md](docs/THREAT-MODEL-HANDOVER.md), [docs/CLAIMS-MATRIX-HANDOVER.md](docs/CLAIMS-MATRIX-HANDOVER.md) — local security/supply-chain and claims review notes.
- `fixtures/` — synthetic training fixtures and the CT-3 Server rehearsal packets.
- `.github/workflows/ci.yml` — read-only test CI definition with no publishing or deployment steps.
- [CHANGELOG.md](CHANGELOG.md), [RELEASE-NOTES.md](RELEASE-NOTES.md), [SECURITY.md](SECURITY.md), [CONTRIBUTING.md](CONTRIBUTING.md), [NOTICE](NOTICE), [LICENSE](LICENSE).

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

Expected: 51 passed. A network-independent clean-copy run of the same suite is documented in the EW-07 evidence (outside this repository).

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

## Limits and non-claims

- Training-structural only: no publication, product acceptance, real import/receive, housing data or production deployment.
- Local authentication is not SSO; no CSRF token beyond the SameSite cookie policy; admin capability has no endpoints. The dispatcher module is not wired to the Server HTTP/UI.
- The profile is a draft; no real E16 publication is claimed. Issue/readiness counts in the Portable demo are derived from the embedded demo positions, not from an approved project profile.
- No physical phone or screen-reader/WCAG certification claim. EW-07 evidence is browser/viewport plus keyboard-only Portable and Server smoke checks, and computed token-contrast checks (54/54 pairs >=4.5:1, min 5.21). axe-core was not available locally; a limited Narrator attempt was made but yielded no verified Handover-control transcript (not counted as a screen-reader pass). A4 print is not re-claimed by this candidate note.
- Update/rollback evidence is EW-05 lineage 0.3→0.4; no fresh 0.6→0.5 rollback is claimed.
- Accepted EW-06 evidence and delivered archives are not tracked in this candidate. The frozen legacy import is tracked unchanged only for historical regression tests (not relicensed; see NOTICE). Do not use the product with real working data.

## License

Apache License 2.0 — see [LICENSE](LICENSE) and [NOTICE](NOTICE). The chosen license aligns this repository with the EDWall Standard project; confirm ownership and licensing with the project lead before any external publication.