# License summary — Handover (EW-08 local candidate)

First-party source in this repository: Apache-2.0 (LICENSE, NOTICE). Legacy Tectum Impact import (legacy/impact-1.2) is historical training material included unchanged for regression tests; it is not relicensed here — review original terms before external publication.

Runtime: Python standard library only. No external runtime packages are declared.

Development/test runners observed locally (not runtime dependencies):

- pytest 9.1.1 — MIT — basis: metadata License-Expression
- pluggy 1.6.0 — MIT — basis: metadata License
- iniconfig 2.3.0 — MIT — basis: metadata License-Expression
- packaging 26.3 — Apache-2.0 OR BSD-2-Clause — basis: metadata License-Expression
- pygments 2.21.0 — BSD-2-Clause — basis: metadata License-Expression
- colorama 0.4.6 — BSD-3-Clause — basis: local licenses/LICENSE.txt three-clause text plus BSD classifier

The non-stdlib import names in source are edwall_contracts and tectum; these are supplied only to the built Server archive from the pinned local CT-3 source, not to the tracked source tree or its clean-copy tests.

Known gaps: local metadata only, no upstream wheel/signature verification, no CT-3 bundled-code license inventory, no network/license database or legal review. Not a clean-license claim.
