# Handover claims matrix — EW-07/EW-08 reconciliation

Reviewed 25.12.2026 against the EW-08 candidate working tree and local EW-06/EW-07/EW-08 evidence. Only tracked source/documentation is in Git; accepted EW-06 evidence and delivered archives stay under `.local/` and `release/` (ignored).

| Claim / area | Status in this candidate | Evidence or correction |
|---|---|---|
| Publication / product acceptance | NOT claimed | All docs retain training-structural only; no remote/CI dispatch, publication or GitHub Release created. |
| Runtime version | 0.6.0-ew06-release runtime lineage; EW-08 adds tests/docs/tooling only | EW-06 canonical archive a0031efd…; EW-07 tag handover-ew07-candidate-0.6.0 stays at 8f8a174; EW-08 candidate tag is local. |
| Portable UI | Synthetic single-file register/passport; EN/RU; light/dark; internal nav; issuance-readiness demo panel | EW-06 ATLAS final Windows/WSL/clean-Windows PASS; demo counts are embedded-position derived, not approved profile. |
| Server UI | EN/RU, Auto/Light/Dark + prefers-color-scheme; RU login; local cookie auth | EW-06 ATLAS final; EW-08 ARIA/keyboard/contrast checks on shipped 0.6.0. |
| Update/rollback | EW-05 lineage only: 0.3.0→0.4.0 pair drill, not fresh 0.6→0.5 | RELEASE-NOTES/README limitations retained. |
| Local auth | Training-mode cookie auth, no SSO, no CSRF token beyond `Origin` + `SameSite=Strict`, `POST /logout`, admin endpoints absent | README/SECURITY/threat model. EW-08 test confirms cross-origin Origin (and null) rejected on cookie-authenticated POST. |
| Dispatcher | Module only, not wired to Server UI/transport | README limitations retain this. |
| Change log 0.6.0 | Corrected in tracked CHANGELOG.md: 0.6 added theme/login/readiness/nav (not 'unchanged from 0.4') | Immutable accepted 0.6 archive changelog still has stale phrase; errata recorded. EW-08 entry added. |
| License | Apache-2.0 for repository, aligned with Standard; NOTICE records legacy boundary | LICENSE/NOTICE; legacy included unchanged for tests and explicitly not relicensed; owner confirmation before publication. |
| Tests | Standalone suite includes the pinned catalog and E20 mismatch checks. The explicit integration suite also requires Contracts and Audit. | Local pytest run verified; hosted CI not run for latest local edits. |
| Secrets/local paths | EW-08 full-history + candidate scan: 0 high-confidence credentials, 0 absolute path findings; 1 broad-review synthetic test password literal triaged | `.local/checks/ew08-handover/full-history-secrets.json`; not an absolute guarantee. |
| Accessibility — ARIA/keyboard | 12 ARIA snapshots (Portable + Server entry/collab × EN/RU × light/dark): invariant issues 0; Portable keyboard 7/7, Server keyboard 5/5 | `A11Y-REPORT.md`, `aria-audit-result.json`; no WCAG claim. |
| Accessibility — contrast | **108 measurements, 0 threshold failures**; text min 5.21:1, focus min 5.17:1, boundary min 4.33:1 | `contrast-states-result.json`; disabled controls absent, Server custom hover absent (unresolved coverage gaps), not full WCAG audit. |
| Accessibility — Windows UIA/Narrator | UIA tree 217 descendants; targeted Narrator Speech Recap confirmed Theme/Search/Export control announcements | `uia-tree.json`, `narrator-recap.png`, `narrator-transcript.txt`; not a full screen-reader journey; NVDA/JAWS absent; no axe-core. |
| Supply chain | SBOM v3 metadata: normalized licenses, purls/refs, metadata/license hashes, dependency graph, source inventory in SBOM.json (canonical-LF for text, raw bytes for binaries), known gaps | SBOM.json/LICENSES.md; binary assets hashed raw; local metadata only, no upstream wheel/signature/index check; CT-3 bundle inventory absent; VULN still not assessed. |
| Reviewer F-01 remediation | Fixed: raw worktree CRLF hashes → canonical LF; all three prior mismatches now match reviewer's clean LF digests (`a4918a53…`, `c0935e23…`, `506e0b9c…`); cross-EOL tests added | `docs/EW-08-HANDOVER.md`, SBOM v3, EW-08 F-01 evidence; new candidate tag r2. |
| Fuzz | Extended deterministic offline run: 20,000 iterations, four targets, findings 0, 0 unexpected exceptions; accepted mutated values are in result | `fuzz-extended-result.json`; bounded `validate_inputs`/`read_submission`/collab JSON/form smoke, not proof. |
| Security web cases | EW-08 regression tests assert Origin rejection, database-only IDs (404 for traversal-like values), malformed/oversize/ZIP-like import 400, count mismatch 422, missing decision 422, pinned ZIP digest rejection before ZipFile | `src/tests/test_ew08_security.py`; no ZIP upload runtime route; no claim of exhaustive attack coverage. |
| Release/community | Local clean-clone/source tarball/draft release and community files prepared; repos remain private pre-release candidates | EW-08 report/evidence; CODEOWNERS handle is `@Kivian-hub`; no publication/push performed. |

## EW-07 findings reconciliation (retained)
- Earlier findings are superseded only where EW-08 says so: axe remains unavailable/skipped; VULN remains not assessed. EW-08 Narrator attempt now has a targeted PASS for three actual controls; it is still not a full screen-reader or WCAG claim.
- Claims register touchpoints: CLAIM-04 license decision Apache-2.0 (Standard alignment) with legacy boundary in NOTICE; CLAIM-06 uses training-structural candidate wording, never product acceptance/publication.