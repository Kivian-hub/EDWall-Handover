# EW-08 Handover — candidate hardening evidence summary

25.12.2026 · local-only, synthetic training-structural. Tag: `handover-ew08-candidate-0.6.0-r2` (F-01 reproducibility remediation; earlier r1 tag `handover-ew08-candidate-0.6.0` stays at 2be5662). The accepted EW-07 tag stays at 8f8a174. No network, push, publication or GitHub Release creation was performed.

## Delivered in this candidate

| Area | Result |
|---|---|
| Runtime | Unchanged 0.6.0-ew06-release UI/runtime; EW-08 adds tests, scripts, metadata and docs. |
| Security web cases | Five regression tests: cookie-auth cross-origin Origin rejected (403) and creates no job; traversal-like attachment/job IDs return 404; ZIP-like/malformed/oversize import returns 400 and leaves state unchanged; import count mismatch and unknown-decision attachment rejected; CT-3 ZIP digest pin checked before ZipFile open. Full pytest: **58 passed** including 2 SBOM cross-EOL tests. |
| Full-history secrets | Reachable Git-history blobs + candidate untracked worktree: high-confidence credentials 0; absolute local path findings 0; broad synthetic test literal reviewed. Scanner is stdlib regex (not external, not absolute guarantee). |
| SBOM v3 | SBOM.json: purls/bom-refs, six dev components with normalized license expressions/evidence, metadata and license-file SHA-256, dependency graph, **145 source hashes** now canonical LF (CRLF/lone-CR normalized; `sourceFilesHash` contract); known gaps and transitive limits. No upstream wheel/signature/index check; CT-3 bundled code not in source SBOM. |
| F-01 remediation | Reviewer found 3/144 hashes were CRLF variants; fixed to LF canonical hashing, regenerated SBOM, added 2 regression tests (58 total). Clean-clone verification: **145/145** raw-file and Git-blob hashes match (EW-08 F-01 evidence, sbom-clean-clone-verification.json). |
| Extended fuzz | Seed 20261225, 20,000 iterations across validate_inputs, read_submission, CollabApplication.read_json/read_form; findings 0; no unexpected exceptions. Bounded smoke only. |
| ARIA/roles/keyboard | 12 raw snapshots (Portable + Server entry/collab × EN/RU × light/dark): 0 invariant issues; Portable keyboard 7/7 checks; Server keyboard-only submit recorded 5/5 checks. |
| Contrast state matrix | 108 measurements, 0 threshold failures: text min 5.21:1, focus min 5.17:1, boundary min 4.33:1. Includes tokens, hover/default button, focus ring, selected row and real status stamp. Unresolved: disabled controls absent, Server custom hover absent. |
| Windows UIA / Narrator | UIA raw tree 217 descendants; UIA SetFocus on Theme/Search/Export; Speech Recap screenshot confirms announcements for Theme (combobox, selected Light), Search tag or object ID (edit), Export view (button). Targeted PASS, not a full screen-reader journey; NVDA/JAWS absent; no axe-core. |
| Release/community | Clean-clone build, source tarball + SHA256SUMS, draft GitHub Release materials and community files prepared locally. CODEOWNERS uses local placeholder @edwall-handover-maintainers; replace with real verified owner handle before publication. |

## Evidence and boundaries

Local detailed evidence is under `.local/checks/ew08-handover/` (outside tracked source). Reports: A11Y-REPORT.md, full-history-secrets.json, fuzz-extended-result.json, SBOM.json/LICENSES.md, aria-audit-result.json, contrast-states-result.json, uia-tree.json, narrator-transcript.txt, and release-engineering artifacts. No WCAG, security-proof, production acceptance or publication claim. VULN remains not assessed honestly.