# License summary — Handover

First-party source in this repository: Apache-2.0 (LICENSE, NOTICE). The source tree includes selected, unmodified Tectum Impact examples (legacy/impact-1.2) for regression tests; it is not relicensed here — review original terms before external publication.

Local review uses the Python standard library. The Server includes transfer, inspection and delivery checks.

Browser runtime: PDF.js 6.5.438, Mozilla Foundation, Apache-2.0. Offline OCR uses Tesseract.js-core 7.0.0 (Apache-2.0) with English and Russian data packages (MIT). See NOTICE.

Development/test runners observed locally (not runtime dependencies):

- pytest 9.1.1 — MIT — basis: metadata License-Expression
- pluggy 1.7.0 — MIT — basis: metadata License
- iniconfig 2.3.1 — MIT — basis: metadata License-Expression
- packaging 26.4 — Apache-2.0 OR BSD-2-Clause — basis: metadata License-Expression
- pygments 2.21.1 — BSD-2-Clause — basis: metadata License-Expression

The Server includes the exchange code in handover/_wire under Apache-2.0.

Known gaps: local metadata only, no upstream wheel/signature verification, no network/license database or legal review. Not a clean-license claim.
