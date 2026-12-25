# Changelog · Handover release line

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