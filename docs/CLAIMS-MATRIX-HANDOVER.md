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
| Tests | 51 passed from a clean tracked archive (CI-equivalent); 1 warning (host pytest cache option when cache plugin suppressed in exploratory run; exact CI command 51 passed) | `.local/checks/ew07-gh/ci-pytest.log`, ci-result.json. Hosted CI not executed (no network). |
| Secrets/local paths | High-confidence credential patterns 0, absolute local path findings 0 in 128 tracked files | `.local/checks/ew07-gh/secrets-scan.json`; broad synthetic test literals reviewed as non-secret. |
| Accessibility | No blanket WCAG claim; axe-core unavailable locally (not downloaded); screen-reader AT not exercised in this pass | See EW-07 a11y report; viewport/keyboard/browser evidence only. |
| Supply chain | Offline SBOM produced; no offline vuln DB/tool found; vulnerability assessment not done | SBOM.json/LICENSES.md; vuln note explicitly not assessed. |