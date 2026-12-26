<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
  <img alt="EDWall · Handover — Clean registers, passports, readiness and reproducible handover sets" src="docs/images/banner-light.svg" width="100%">
</picture>

<p><strong>Clean registers. Proven completeness. Reproducible customer handover.</strong></p>

<p>
  <a href="#why-edwall-handover">Why Handover?</a> ·
  <a href="#ecosystem">Ecosystem</a> ·
  <a href="#quickstart"><strong>Quickstart</strong></a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#russian">Русский</a>
</p>

<p>
  <a href="https://github.com/Kivian-hub/EDWall-Handover/actions/workflows/ci.yml"><img alt="Handover CI" src="https://github.com/Kivian-hub/EDWall-Handover/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Apache-2.0 License" src="https://img.shields.io/badge/license-Apache--2.0-124f43"></a>
  <img alt="Python stdlib" src="https://img.shields.io/badge/runtime-Python%20stdlib%20%7C%20Single%20HTML-3776ab">
  <img alt="Status" src="https://img.shields.io/badge/status-private%20pre--release-a14021">
</p>

</div>

> **Publication status:** Private pre-release / training-structural candidate. All linked `EDWall-*` repositories on GitHub remain private for now. All fixtures and demonstrations use synthetic training data only.

**EDWall Handover** turns approved engineering facts (**E16** from Audit) and verified 3D bindings (**E17** from 3D) into clean registers, equipment passports, five-metric readiness assessments under a versioned **E04** profile, reproducible **E20** delivery archives, and authenticated **E21 / E30** customer decisions.

---

<a id="why-edwall-handover"></a>

## 0.6.5 · Working with this update

Browse the engineering register in pages of 100. Selecting another row updates its passport without rebuilding all entries. The View menu contains export, import and restore. Incoming Audit review packets stay separate from the sample register and from registered customer decisions.

## Quickstart

For direct offline exchange, place **Handover.html** beside Audit Portable or use the verified suite. Calculate in Audit and choose **Send to Handover**. Review the register and exchange row comments and save their history or use [the file fallback](docs/AUDIT-PORTABLE.md). Save the packet before closing. Receipts and local notes do not approve E16.

**Requirements:** Python ≥ 3.10 (verified on 3.14). Core runtime has **no external Python dependencies**. Note that registered E20/E21/E30 server delivery routes import `edwall_contracts` and `tectum` (bundled from the pinned local CT-3 source outside this tracked tree).

```powershell
# Standalone suite, including the versioned return and receipt catalog
$env:PYTHONPATH = "src"
python -B -m pytest -q src/tests
python -B scripts/check_repository.py

# Build a fresh standalone Portable HTML prototype (starts in Atlas with the device theme)
python -B -m handover.build_prototype --output .local/handover-portable.html

# Create a local auth database user and launch the loopback Server CLI
python -B -m handover.server_local auth-add --auth-db .local/auth.sqlite --username reviewer --role reviewer
python -B -m handover.server_local serve --data-dir .local/state --auth-db .local/auth.sqlite --port 8765

# Regenerate the SBOM using LF-canonical text and raw binary bytes
python -B scripts/generate_sbom.py
```

---

## Verification scope

The default CI job checks the standalone register, the E20 consistency rules and the pinned E18/E19/E30 catalog. For a local integration run with the original dependency sources, set the paths to your installed copies. The example assumes sibling checkouts. Missing dependencies fail the integration run.

~~~powershell
$env:PYTHONPATH = "src;../Contracts/src;../Audit/src"
python -B -m pytest -q -rs src/tests --with-integration
~~~

The [registered delivery guide](docs/REGISTERED-RECEIVE.md) describes the required archive members, full-scope checks and historical replay. See [fixture provenance](fixtures/contracts/README.md) for the catalog revision and example inputs.

Portable passport links include the source snapshot and object revision. Saving and importing a view preserves up to 240 search characters. A longer query remains visible and blocks export until corrected.

## Key Advantages / Why EDWall Handover?

- **Honest five-metric readiness** — reports data, documents, relations, 3D geometry bindings, and critical issues with explicit denominators and exclusions instead of hiding gaps behind a blended percentage.
- **Provenance on every fact** — attributes, relations, and model bindings trace directly back to decision IDs, evidence IDs, and pinned upstream publications (`E04`, `E16`, `E17`).
- **Immutable decision & delivery lineage** — append-only decision history with expiring exceptions, withdrawals, compare-and-set `expectedGeneration`, and digest-pinned `E20` / `E21` / `E30` customer receipts.
- **Zero-dependency core** — Python standard library runtime and self-contained offline Portable HTML with pure DOM rendering (0 `.innerHTML =` calls) and strict CSP headers.
- **Accessible workspaces** — Atlas and EIMS support light, dark and system settings, English and Russian labels, keyboard focus and reduced motion.

---

<a id="ecosystem"></a>

## EDWall Ecosystem (7 Repositories)

[Repository map and cross-module responsibilities](https://github.com/Kivian-hub/EDWall-System#edwall-ecosystem) · Access requires membership while private.

## Portable vs. Server Comparison

| Capability | Portable (`build_prototype.py`) | Server (`handover.server_local`) |
|---|---|---|
| Purpose | Offline Audit review and separate synthetic example | Loopback WSGI rehearsal & registered delivery |
| Runtime deps | Single self-contained HTML (no server) | Python stdlib for core `/login`, `/collab`, decisions; requires `edwall_contracts` / `tectum` for E20/E21/E30 registered receive & delivery routes |
| Data source | Audit review packet in memory and separate training fixtures | SQLite decision/collab stores + optional `--auth-db` |
| Auth & CSRF | N/A (local browser `localStorage` only) | PBKDF2 cookie auth, `HttpOnly; SameSite=Strict`, `POST /logout`, Origin check |
| Themes / Locale | Atlas or EIMS · Light, Dark, Auto · EN/RU | Atlas or EIMS · Light, Dark, Auto · EN/RU |
| Print & A11y | `@media print` passport sheet, skip-link, `aria-pressed` | `@media print`, skip-link, strict CSP (`frame-ancestors 'none'`, `Referrer-Policy: no-referrer`) |

---

## Walkthrough

[Open the Handover 0.6.5 release](https://github.com/Kivian-hub/EDWall-Handover/releases/tag/v0.6.5) · [Download the complete offline Suite](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v0.3.5/EDWall-Hub-0.3.5-Portable-Suite.zip)

**Atlas** uses document headings, precise identifiers and ruled sections. **EIMS** groups tools around the working data and uses a sidebar on wide displays. Choose a light or dark theme independently, or use **Auto** to follow the device. The selection is local when browser storage is available.

Use **Ctrl+K** or **Command+K** in the training register or Audit review. Follow a row to its passport and check issuance readiness. Changing the interface or theme on the server keeps your draft in the current form.

<details>
  <summary>Play the seven-screen walkthrough · 21 seconds</summary>

![Handover on synthetic data, Atlas and EIMS, search and language changes](docs/images/demo-walkthrough.gif)

</details>

## Screenshots

| Atlas | EIMS |
| --- | --- |
| ![Light Atlas](docs/images/handover-light.png) | ![Light EIMS](docs/images/handover-eims-light.png) |
| ![Dark Atlas](docs/images/handover-atlas-dark.png) | ![Dark EIMS](docs/images/handover-dark.png) |

[Readiness](docs/images/handover-readiness.png) · [Search](docs/images/handover-search.png) · [Russian interface](docs/images/handover-ru.png) · [Phone layout](docs/images/handover-mobile.png) · [E21 response, Atlas](docs/images/handover-e21-light.png) · [E21 response, EIMS](docs/images/handover-e21-dark.png)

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

## Documentation & Security

- [Registered Receive & Delivery Protocol](docs/REGISTERED-RECEIVE.md)
- [Threat Model (Handover)](docs/THREAT-MODEL-HANDOVER.md)
- [Claims Matrix (Handover)](docs/CLAIMS-MATRIX-HANDOVER.md)
- [EW-08 Hardening Evidence Summary](docs/EW-08-HANDOVER.md)
- [`SBOM.json`](SBOM.json) · [`LICENSES.md`](LICENSES.md) · [`RELEASE-NOTES.md`](RELEASE-NOTES.md) · [`SECURITY.md`](SECURITY.md) · [`CHANGELOG.md`](CHANGELOG.md)

## Repository Layout

- `src/handover/` — register assembly, intake validation, readiness, decisions, WSGI Server, E20/E21/E30 delivery, cookie auth, and Portable builder
- `src/tests/` — standalone and explicit integration tests covering EW-08 security regressions, SBOM cross-EOL/binary reproducibility, Stage 2–3 UI/header smoke tests, and E20/E21/E30 delivery flows
- `fixtures/` — synthetic training fixtures and CT-3 Server rehearsal packets
- `scripts/` — `check_repository.py` (includes SVG XML check), `generate_sbom.py`, `fuzz_handover.py`
- `docs/` — threat model, claims matrix, registered-receive protocol, screenshots & walkthrough GIF
- `.github/` — SHA-pinned read-only CI (`ci.yml`), `dependabot.yml` (`open-pull-requests-limit: 0`), `CODEOWNERS` (`@Kivian-hub`), issue/PR templates

> Synthetic training data only. Preserved `legacy/impact-1.2` import (70 tracked files) and `LEGACY-MAP.json` are tracked read-only for historical regression reproducibility (see [NOTICE](NOTICE)).

---

<a id="russian"></a>

## Русский

> **Статус:** приватный pre-release / учебно-структурный кандидат. Все связанные репозитории `EDWall-*` на GitHub сейчас остаются приватными.

Для прямой передачи из Audit положите Handover.html рядом с HTML Audit или используйте комплект. В Audit нажмите **Передать в Handover**. [Инструкция по сверке и возврату замечания](docs/AUDIT-PORTABLE.md#русский). Перед закрытием сохраните пакет. Квитанция не даёт согласования E16.

**EDWall · Handover** формирует чистые реестры, паспорта оборудования, расчёт комплектности по профилю **E04**, воспроизводимые комплекты выдачи **E20** и регистрирует решения заказчика (**E21 / E30**) на основе согласованных данных Audit (**E16**) и подтверждённых связей 3D (**E17**).

- Выберите Atlas или EIMS. Светлая и тёмная темы доступны в обоих интерфейсах. Режим «Авто» следует настройкам устройства. Для поиска нажмите Ctrl+K или ⌘K.
- **Нулевые runtime-зависимости ядра:** стандартная библиотека Python и автономный HTML (0 вызовов `.innerHTML =`, строгий CSP с `frame-ancestors 'none'`). Маршруты зарегистрированной выдачи E20/E21/E30 требуют `edwall_contracts` и `tectum`.
- **Проверка:** `PYTHONPATH=src python -B -m pytest -q src/tests` для автономного набора, с параметром `--with-integration` для набора с Contracts и Audit, `python -B scripts/check_repository.py` и `python -B scripts/generate_sbom.py`.
- **Лицензия:** [Apache License 2.0](LICENSE) · [NOTICE](NOTICE) · [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md).
