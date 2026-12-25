<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
  <img alt="EDWall · Handover — Clean registers, passports, readiness and reproducible handover sets" src="docs/images/banner-light.svg" width="100%">
</picture>

<p><strong>Clean registers. Proven completeness. Reproducible customer handover.</strong></p>

<p>
  <a href="#quickstart"><strong>Quickstart</strong></a> ·
  <a href="#walkthrough">Walkthrough</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#russian">Русский</a>
</p>

<p>
  <a href="https://github.com/Kivian-hub/EDWall-Handover/actions/workflows/ci.yml"><img alt="Handover CI" src="https://github.com/Kivian-hub/EDWall-Handover/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Apache-2.0 License" src="https://img.shields.io/badge/license-Apache--2.0-124f43"></a>
  <img alt="Python stdlib" src="https://img.shields.io/badge/runtime-Python%20stdlib%20%7C%20Single%20HTML-3776ab">
  <img alt="Tests" src="https://img.shields.io/badge/pytest-70%20passed-126953">
</p>

</div>

**EDWall Handover** turns approved engineering facts (**E16** from Audit) and verified 3D bindings (**E17** from 3D) into clean registers, equipment passports, five-metric readiness assessments under a versioned **E04** profile, reproducible **E20** delivery archives, and authenticated **E21 / E30** customer decisions.

---

## Walkthrough

![EDWall Handover walkthrough: register, equipment passport, readiness scoring, Russian locale, dark theme and E21 customer form](docs/images/demo-walkthrough.gif)

---

## Screenshots

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/handover-light.png" alt="EDWall Handover Portable in light Atlas theme" width="100%">
      <br><sub><b>Register &amp; Passport (Light Atlas)</b> — readiness metrics &amp; linked provenance</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/handover-dark.png" alt="EDWall Handover Portable in dark Atlas theme" width="100%">
      <br><sub><b>Register &amp; Passport (Dark Atlas)</b> — full data parity &amp; keyboard focus</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/handover-ru.png" alt="EDWall Handover Russian interface" width="100%">
      <br><sub><b>Русский интерфейс</b> — EN/RU switching &amp; printable light passport sheet</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/handover-e21-light.png" alt="Authenticated E21 customer acceptance form in Atlas light theme" width="100%">
      <br><sub><b>E21 Customer Acceptance Form</b> — strict CSP (no JS), Atlas light/dark &amp; EN/RU</sub>
    </td>
  </tr>
</table>

<details>
  <summary>View E21 customer acceptance form in Dark Atlas theme</summary>
  <img src="docs/images/handover-e21-dark.png" alt="E21 customer acceptance form in dark Atlas theme" width="100%">
</details>

---

## Architecture

```mermaid
flowchart LR
    E04["Standard\nE04 Profile"] --> HO["EDWall Handover\nRegister · Passports · Readiness"]
    E16["Audit\nE16 Approved Facts"] --> HO
    E17["3D\nE17 Verified Bindings"] --> HO
    HO -->|"E20 archive +\nSHA-256 manifest"| CUST["Recipient\nE21 Browser Form"]
    CUST -->|"E21 decision &\ncomments"| HO
    HO -->|"E30 separate delivery\n& acceptance status"| HUB["EDWall Hub"]
```

---

## Key Features

- **Five-metric completeness engine** — data, documents, relations, 3D bindings, and critical issues with explicit denominators and blockers (never hides missing items behind an average percentage).
- **Immutable decision history** — full, partial, or conditional acceptance with expiring exceptions, authors, and policy pins.
- **Registered E20 / E21 / E30 delivery** — authenticated receiver & browser customer form rendered in **Atlas** with strict CSP (`default-src 'none'; style-src 'unsafe-inline'; form-action 'self'`).
- **Safe DOM rendering** — pure DOM builders (`replaceChildren`, `textContent`) with **0 `.innerHTML =` calls** in Portable JS.
- **Zero runtime dependencies** — Python standard library + self-contained offline HTML with print stylesheet (`@media print`).

---

## Quickstart

**Requirements:** Python ≥ 3.10 (verified on 3.14). Runtime has **no external Python dependencies**.

```powershell
# Run full test suite (70 tests) & repository metadata check
$env:PYTHONPATH = "src"
python -B -m pytest -q src/tests
python -B scripts/check_repository.py

# Build a fresh standalone Portable HTML prototype
python -B -m handover.build_prototype --output .local/handover-portable.html

# Regenerate reproducible LF-canonical SBOM (153 files)
python -B scripts/generate_sbom.py
```

---

## Repository Layout

- `src/handover/` — register assembly, intake validation, readiness, decisions, WSGI Server, E20/E21/E30 delivery, cookie auth, and Portable builder
- `src/tests/` — `70` pytest tests including EW-08 security regressions, SBOM cross-EOL reproducibility, and E20/E21/E30 delivery flows
- `fixtures/` — synthetic training fixtures and CT-3 Server rehearsal packets
- `scripts/` — `check_repository.py`, `generate_sbom.py`, `fuzz_handover.py`
- `docs/` — threat model, claims matrix, registered-receive protocol, screenshots & walkthrough GIF
- `.github/` — SHA-pinned read-only CI (`ci.yml`), `dependabot.yml`, `CODEOWNERS`, issue/PR templates
- [`SBOM.json`](SBOM.json) · [`LICENSES.md`](LICENSES.md) · [`RELEASE-NOTES.md`](RELEASE-NOTES.md) · [`SECURITY.md`](SECURITY.md) · [`CHANGELOG.md`](CHANGELOG.md)

> Synthetic training data only. Preserved `legacy/impact-1.2` import and `LEGACY-MAP.json` are tracked read-only for historical regression reproducibility (see [NOTICE](NOTICE)).

---

<a id="russian"></a>

## Русский

**EDWall · Handover** формирует чистые реестры, паспорта оборудования, расчёт комплектности по профилю **E04**, воспроизводимые комплекты выдачи **E20** и регистрирует решения заказчика (**E21 / E30**) на основе согласованных данных Audit (**E16**) и подтверждённых связей 3D (**E17**).

- **Нулевые runtime-зависимости:** только стандартная библиотека Python и автономный HTML (0 вызовов `.innerHTML =`, строгий CSP).
- **Форма приёмки заказчика E21:** оформлена в дизайн-системе «Атлас» (светлая/тёмная темы, EN/RU, печать, skip-link) без JavaScript.
- **Проверка:** `PYTHONPATH=src python -B -m pytest -q src/tests` (`70 passed`) и `python -B scripts/check_repository.py`.
- **Лицензия:** [Apache License 2.0](LICENSE) · [NOTICE](NOTICE) · [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md).
