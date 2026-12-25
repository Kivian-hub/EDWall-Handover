# EW-07 Handover — local candidate release notes

Candidate tag: `handover-ew07-candidate-0.6.0` (local only; not pushed or published).
Source version line: **0.6.0-ew06-release**. EW-06 canonical archive: `EW06-Handover-0.6.0.zip` sha256 `a0031efd434e9083397cc424d8a7970f35b486352bf4d02808af5a2f2a788957`; release record `68c692b8…`. These accepted EW-06 assets remain outside this tracked candidate in the local workspace.

## What the candidate contains

- Complete Python source for the synthetic Handover Portable builder, decision/collaboration Server, local authentication and ACL, withdrawal protocol, dispatcher and build_pair tooling.
- Synthetic fixtures, pytest suite and read-only CI definition.
- EW-07 local documentation, license, notice, security/contribution notes and machine SBOM.

## Recent verified behavior (training-structural)

- EW-06 0.6.0 canonical files were exercised on Windows Chrome/Edge, WSL Chromium and clean Windows Sandbox Edge: Portable and Server, EN/RU, light/dark, 1440/390; full-ATLAS PASS on the three stands (see local EW-06 evidence outside this repo).
- Added 0.6.0 features: Server theme control (Auto/Light/Dark + prefers-color-scheme), EN/RU login, Portable global nav and §06 issuance-readiness preview, Server global nav.
- 0.5.0 → 0.6.0 features are verified; 0.3.0→0.4.0 pair rollback evidence remains historical lineage only (not a fresh 0.6.0→0.5.0 drill).

## Explicit remaining boundaries / warnings

- Training-structural only: not publication, not product acceptance. Only synthetic data.
- Local cookie auth is training-mode, not SSO; no CSRF token beyond SameSite; admin capability has no admin endpoint. Dispatcher is not wired to the Server HTTP/UI or real transport.
- Profile draft; no real E16 publication; production receive is not implemented. Portable readiness counts are derived from demo snapshot positions, not an approved profile assessment.
- No physical phone, screen-reader/WCAG certification or new A4 print claim. EW-07 adds keyboard-only Portable/Server smoke and computed token-contrast checks (54/54 pairs >=4.5:1); axe-core unavailable locally; limited Narrator attempt did not verify a Handover-control transcript (not counted as PASS). No real deployment/remote CI run. Hosted CI has not been executed; EW-07 CI reproducibility was run from a local clean archive with no network.
- Git remote operations (fetch/push/pull), publication, deployment and GitHub Actions dispatch were not performed.