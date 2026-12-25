# License summary — Handover (EW-07 local candidate)

First-party source in this repository: Apache-2.0 (LICENSE, NOTICE). Legacy Tectum Impact import (legacy/impact-1.2) is historical training material included unchanged for regression tests; it is not relicensed here — review original terms before external publication.

Runtime: Python standard library only. No external runtime packages are declared.

Development/test runners observed locally (not runtime dependencies):

- pytest 9.1.1 — MIT
- pluggy 1.6.0 — MIT
- iniconfig 2.3.0 — MIT
- packaging 26.3 — Apache-2.0 OR BSD-2-Clause
- pygments 2.21.0 — BSD-2-Clause
- colorama 0.4.6 — License :: OSI Approved :: BSD License

The non-stdlib import names in source are edwall_contracts and tectum; these are supplied only to the built Server archive from the pinned local CT-3 source, not to the tracked source tree or its clean-copy tests.

No network, license or vulnerability database was consulted; the VULN note separately records 'not assessed'.
