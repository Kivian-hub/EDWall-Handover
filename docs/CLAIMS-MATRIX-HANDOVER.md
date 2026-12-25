# Handover claims matrix — EW-07 documentation reconciliation

Reviewed 2026-12-25 against the canonical 0.6.0 working tree and the local EW-06/EW-07 evidence. Only tracked source/documentation is in Git; accepted evidence and delivered archives stay under `.local/` and `release/` (ignored).

| Claim / area | Status in this candidate | Evidence or correction |
|---|---|---|
| Publication / product acceptance | NOT claimed | All docs retain training-structural only; no remote/CI dispatch was performed. |
| Runtime version | 0.6.0-ew06-release (source code and release lineage) | EW-06 canonical archive a0031efd…; this EW-07 repo commit is repository preparation, not a new release record. |
| Portable UI | Synthetic single-file register/passport; EN/RU, light/dark; internal nav; issuance-readiness demo panel | ATLAS final after gap fixes: Windows Chrome+Edge, WSL Chromium, clean Windows Edge PASS. Demo counts are derived from embedded positions, not an approved profile. |
| Server UI | EN/RU, themes Auto/Light/Dark + prefers-color-scheme; RU login; local cookie auth | ATLAS final: both pages × widths 1440/390 × EN/RU × light/dark; role checks PASS. |
| Update/rollback | EW-05 lineage only: 0.3.0→0.4.0 pair drill, not fresh 0.6→0.5 | RELEASE-NOTES/README limitations corrected to say lineage only. |
| Local auth | Training-mode cookie auth, no SSO, no CSRF beyond SameSite, admin endpoints absent | Listed in README, SECURITY.md, RELEASE-NOTES.md and threat model. |
| Dispatcher | Module only, not wired to Server UI/transport | README and limitations retain this. |
| Previous README statements | Replaced: it previously said Server still in plan and linked outside local docs; old wording was stale | New README describes implemented candidate, repo-local links, and current limits. |
| Change log 0.6.0 | Corrected in tracked CHANGELOG.md: 0.6 added theme/login/readiness/nav (not 'unchanged from 0.4') | The immutable accepted 0.6 archive's bundled changelog still has the stale phrase; recorded errata here and in tracked CHANGELOG. |
| License | Apache-2.0 for repository, aligned with Standard; NOTICE records legacy boundary | LICENSE/NOTICE added; legacy/impact-1.2 is included unchanged for historical tests and explicitly not relicensed. Owner confirmation before publication still required. |
| Tests | 51 passed from a clean tracked archive (CI-equivalent), warning none; compileall exit 0; version import 0.6.0-ew06-release | `.local/checks/ew07-gh/ci-pytest.log`, ci-result.json. Hosted CI not executed (no network). |
| Secrets/local paths | High-confidence credential patterns 0, absolute local path findings 0 in 135 tracked files | `.local/checks/ew07-gh/secrets-scan.json`; broad synthetic test literals reviewed as non-secret. |
| Accessibility — axe | **skipped/unavailable**: no axe-core or equivalent package locally (node_modules, npm global/cache, require.resolve); not downloaded; no violations/pass claimed | `A11Y-REPORT.md` 04b827ff…, `axe-discovery.json` 0f641f78… |
| Accessibility — keyboard | **PASS smoke**: Portable Chrome 1440 (Ctrl+K search focus, Escape clears, visible focus ring, Tab order, 0 nameless controls, RU dark nav, pageErrors 0) and Server keyboard-only decision entry (Tab→type ID→ArrowDown conditional→Enter recorded, focus ring every step); no full WCAG claim | `a11y-smoke-result.json` b02a912e…; `keyboard-server-result.json` 47715387… |
| Accessibility — contrast | **54/54 computed token pairs pass 4.5:1** across Portable light/dark and Server /entry + /collab light/dark; min 5.21:1 (warn/warnbg light); actual computed CSS vars on shipped 0.6.0 | `contrast-result.json` 8631f753…; token contrast only, not full WCAG audit |
| Accessibility — screen reader | **Partial/not passed**: Narrator 10.0.26100.10075 launched against headed Portable, Speech Recap captured Chrome window/title/address-bar/browser controls but no verified Handover-control transcript from programmatic tabs; no screen-reader PASS. NVDA/JAWS absent; Orca 1.4.0 app not claimed. No WCAG/NVDA/JAWS claim. | `A11Y-REPORT.md`; `narrator-recap.png`; `narrator-attempt{3,4,5}-result.json`; remaining gap. |
| Supply chain | Offline SBOM produced; no offline vuln DB/tool found; vulnerability assessment not done | SBOM.json/LICENSES.md; vuln note explicitly not assessed. |

## EW-07 findings reconciliation (P1 follow-up, 25.12.2026)
- Claims above were checked against the actual EW-07 run outputs, not just planned tasks: axe remains **skipped/unavailable**, VULN remains **not assessed** (no offline DB), and the live Narrator attempt is **not counted as a screen-reader PASS**. Keyboard and contrast smoke PASS results are limited to the stated controls/token pairs.
- Claims register touchpoints: CLAIM-04 Handover license decision is Apache-2.0 (Standard alignment) with legacy boundary in NOTICE; CLAIM-06 uses training-structural candidate wording, never product acceptance/publication. No stale 'Server in plan' or 'all tests in legacy only' wording remains in README.
