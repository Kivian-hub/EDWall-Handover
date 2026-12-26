# EW-08 Handover release notes

## 0.6.3-ew08.1 • 2026-12-26

- Exchange multiple comments per row with Audit Portable 0.1.0rc6. See receipts, select a message to inspect its source and save the packet-specific history.
- Send the complete ordered list of source IDs to Hub for search, with scope, date and packet digest only.
- Merge discussion files without duplicate IDs. Older peers retain the original single-comment return path.
- Review 3D tag counts or supplied costs in the existing register. Training, signed-in workflows and E16 remain separate. See the [offline guide](docs/AUDIT-PORTABLE.md).

## 0.6.2-ew08.1 • 2026-12-26

- Open Audit review packets directly from Audit Portable or from a saved JSON file. A separate bilingual review register shows exact amounts, recipients, evidence and blocked calculations.
- Return a receipt and one row comment to the original Audit window. Use the file fallback when the window is unavailable or receipt is unconfirmed.
- The receiver checks packet integrity, per-unit totals and conflicting repeats in the current tab. Save the packet before closing. The training example and registered Server paths remain separate.
- Local reviewer notes and transport receipts do not approve E16 or authorize delivery. See the [offline review guide](docs/AUDIT-PORTABLE.md).

## 0.6.1-ew08.1 • 2026-12-26

- Reject changed parent bytes on registered receive retries. Valid retries can still reuse stored parents.
- Reject blank approved values and conflicting class declarations for the same object in the E16 bridge.
- Restore browser sign-in and form posts by retaining same-origin request metadata. Foreign and null origins remain blocked.
- Portable content is unchanged.

## Historical local candidate

Candidate tag: **`handover-ew08-candidate-0.6.0-r2`** (local only; not pushed or published). Earlier `handover-ew08-candidate-0.6.0` (commit 2be5662) and accepted EW-07 tag `handover-ew07-candidate-0.6.0` remain.
Source version line: **0.6.0-ew06-release**. EW-06 canonical archive: `EW06-Handover-0.6.0.zip` sha256 `a0031efd434e9083397cc424d8a7970f35b486352bf4d02808af5a2f2a788957`; release record `68c692b8…`. These accepted EW-06 assets remain outside this tracked candidate in the local workspace.

## What the candidate contains

- Complete Python source for the synthetic Handover Portable builder, decision/collaboration Server, local authentication and ACL, withdrawal protocol, dispatcher and build_pair tooling.
- Synthetic fixtures, pytest suite and read-only CI definition.
- EW-08 local documentation, license, notice, security/contribution/community files and machine SBOM with metadata and hashes.

## Recent verified behavior (training-structural)

- EW-06 0.6.0 canonical files were exercised on Windows Chrome/Edge, WSL Chromium and clean Windows Sandbox Edge: Portable and Server, EN/RU, light/dark, 1440/390; full-ATLAS PASS on the three stands (see local EW-06 evidence outside this repo).
- Added 0.6.0 features: Server theme control (Auto/Light/Dark + prefers-color-scheme), EN/RU login, Portable global nav and §06 issuance-readiness preview, Server global nav.
- 0.5.0 → 0.6.0 features are verified; 0.3.0→0.4.0 pair rollback evidence remains historical lineage only (not a fresh 0.6.0→0.5.0 drill).
- EW-08 r2 fixes independent-review F-01: SBOM v3 records canonical-LF SHA-256/byte counts for text files (now raw bytes for binary assets too); two cross-EOL tests added (58 passed at r2).
- Current local follow-up includes the E20 consistency guard, Portable history and view fixes, and the [separate integration suite](README.md#verification-scope).
- Earlier audit remediation (2026-12-26): Stages 0–3 completed — SVG XML & badge fixes (`E04 · E16–E21 · E30`), clean-clone skips in `test_exchange_out.py`, binary-safe `generate_sbom.py` (163 files), `aria-pressed` fix, **Atlas Light** default with Dark & Auto (OS), localized `.io-bar` file button, `@media print` & 3-col `.filters`, strict CSP (`frame-ancestors 'none'`) & `Referrer-Policy` across Server HTML routes, `pyproject.toml`, refreshed `handover-light.png`, and `test_server_delivery_smoke.py` (**75 tests** total).

## Explicit remaining boundaries / warnings

- Training-structural only: not publication, not product acceptance. Only synthetic data.
- Local cookie auth is training-mode, not SSO; no CSRF token beyond SameSite; admin capability has no admin endpoint. Dispatcher is not wired to the Server HTTP/UI or real transport.
- Profile draft; no real E16 publication; production receive is not implemented. Portable readiness counts are derived from demo snapshot positions, not an approved profile assessment.
- No physical phone, screen-reader/WCAG certification or new A4 print claim. EW-08 adds 12-state ARIA snapshots, Portable/Server keyboard smoke, expanded contrast state matrix (108 measurements, 0 threshold failures, min text 5.21:1 and min focus 5.17:1), raw Windows UIA tree and a targeted Narrator speech-recap for Theme/Search/Export controls (not a full journey). Residuals: Server hover style absent, disabled state not present, axe-core unavailable. Hosted CI not run; EW-08 clean-clone build is local/no-network.
- Git remote operations (fetch/push/pull), publication, deployment and GitHub Actions dispatch were not performed.
