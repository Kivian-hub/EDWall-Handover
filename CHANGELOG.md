# Changelog · Handover release line

## 0.6.5 · 2026-12-27

Browse the engineering register in pages of 100. Selecting another row updates its passport without rebuilding all entries. The View menu contains export, import and restore. Incoming Audit review packets stay separate from the sample register and from registered customer decisions.

## 0.6.4 · Atlas and EIMS

- Choose Atlas or EIMS independently of light, dark or automatic mode. Keep the current selection and search when switching.
- Use keyboard search, labeled mobile navigation and larger touch targets.
- Use **Ctrl+K** or **Command+K** in the training register or Audit review. Follow a row to its passport and check issuance readiness. Changing the interface or theme on the server keeps your draft in the current form.
- Refresh screenshots and the optional walkthrough using synthetic records.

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

## Local follow-up • 2026-12-26

- Registered delivery checks E20 against the assessed register and original E16/E17 publications before issue and on later reads and decisions.
- Portable links track selection and snapshot. Back restores keyboard focus. Search view files preserve up to 240 characters and report overflow in the active language.
- The standalone suite uses a pinned payload catalog. Run the explicit integration suite for the registered receiver and Audit checks.

## Audit remediation (Stages 0–3, local, 2026-12-26)
- Stage 0: Fixed XML escaping (`&` → `&amp;`) and badge label (`E04 · E16–E21 · E30`, removed unimplemented `E28–E29`) in `docs/images/banner-light.svg` and `banner-dark.svg`. Guarded sibling `Contracts`/`Audit` checks in `src/tests/test_exchange_out.py` with `skipTest` for clean-clone CI. Updated `scripts/generate_sbom.py` to hash binary assets as raw bytes and normalize EOL to LF only for text files. Fixed `aria-pressed` string serialization in `prototype.js`. Defaulted Portable and Server UI to **Atlas Light** (`data-theme="light"`) while keeping Dark and Auto (OS) working.
- Stages 2–3: Styled `.io-bar` inside `<main>` with localized hidden file input button (eliminating browser-locale file picker text), fixed `@media print` (hiding `.io-bar`/`.readiness`, resetting `--paper`/`--surface`), balanced 3-column `.filters` grid, fixed `#object=` navigation without locking search filter, localized `skip-link`/`nav` labels, and raised touch targets. Added strict CSP (`frame-ancestors 'none'`), `Referrer-Policy: no-referrer`, `theme=auto`, error-code translations, sign-out button, proper `<body>` tags, Atlas styling, empty-state messages, translated status summaries, and print/reduced-motion rules across `server_local.py`, `server_delivery.py`, `collaboration.py`, and `decision_entry.py`. Retook `docs/images/handover-light.png`. Added `src/tests/test_server_delivery_smoke.py`.
- Stage 1: Added minimal `pyproject.toml`, updated `README.md` with private pre-release status, key advantages, 7-repo ecosystem table, Server CLI quickstart, and Portable vs Server comparison. Synced community/security/threat/claims docs and added SVG XML checks to `scripts/check_repository.py`. Kept `.github/dependabot.yml` at `open-pull-requests-limit: 0`.

## EW-08 F-01 remediation r2 (local, 2026-12-25)
- Reviewer HIGH F-01: SBOM source hashes were raw working-tree bytes; 3 CRLF worktree files did not match clean-clone LF. SBOM v3 now hashes canonical LF bytes and reports canonical byte counts; all 145 sourceFiles match clean clone.
- Added 2 cross-EOL/SBOM regression tests → 58 passed; no runtime/UI change. New candidate tag handover-ew08-candidate-0.6.0-r2; earlier tags remain.

## EW-08 candidate (local, 2026-12-25)
- Repository hardening only, runtime/UI code unchanged from 0.6.0-ew06-release.
- Added 5 security regression tests (56 total): cookie-auth Origin CSRF rejection, traversal-like attachment/job IDs, malformed/oversize/ZIP-like import rejection, count mismatch, pinned CT-3 ZIP digest check before ZipFile open.
- Extended deterministic fuzz harness to four targets (20,000 iterations run); completed SBOM metadata/refs/hashes/license normalization; added community files (issue forms, PR template, CODEOWNERS placeholder, code of conduct, support, maintainers).
- EW-08 accessibility evidence: ARIA/role snapshots, keyboard, contrast state matrix, Windows UIA and targeted Narrator speech-recap.

## EW-07 candidate (local, 2026-12-25)
- Repository preparation only: README/LICENSE/NOTICE/CI/release notes; no runtime change to 0.6.0-ew06-release.
- Documentation correction: the tracked changelog supersedes the stale line in the untracked accepted EW-06 package's bundled changelog (which said 0.6.0 semantics were unchanged from 0.4.0).

## 0.6.0-ew06-release (2026-12-25) — EW-06 ATLAS gap fixes
- Server: query theme control (auto/light/dark) with prefers-color-scheme when auto; effective dark/light backgrounds on /collab and decision form.
- Server: RU login page with EN/RU and theme links; redirect preserves language/theme.
- Portable: internal global navigation (Register / Issuance readiness / Passport) and §06-style issuance-readiness panel: per-group met/applicable counts, issuance stamp/context, excluded model applicability with link to the record; demo-basis labelled.
- Server: shared autonomous EDWall · Handover global nav; role/local-auth limits retained.

## 0.5.0-ew06-release (2026-12-25)
- Canonical release record (ew06-release-record-1), bilingual docs, demo-project inventory and reproducible package verification.

## 0.4.0-withdraw-auth-rehearsal (2026-12-25)
- Append-only withdrawal protocol and effective_history / generation; POST /collab/withdraw; withdrawn-retry 409.
- Local auth (PBKDF2, hashed session cookies, /login, /logout, auth-add), capability ACL with live grant/revoke.
- expectedGeneration compare-and-set for multi-writer decisions; stale 409 STALE_REVISION.
- Durable multi-recipient dispatch.py (module-level, unit-tested).

## 0.3.0-collab-rehearsal (2026-12-24)
- Threaded loopback Server, collaboration workspace, EN/RU decision entry and /collab, export/import, attachments/jobs, optional training identities file.
