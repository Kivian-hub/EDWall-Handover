# Exchange fixtures

The catalog in this directory is the unmodified LF copy of EDWall Contracts src/edwall_contracts/payloads-0.1.3.json at commit 29bcff05d1b368df0672094b1342a603263f5036. Its SHA-256 is a9bc6beb3ff51afdfd9e9968755f63a777c9f97ecd7acc20d5fc72a765e0dd71. Copyright 2026 EDWall contributors, Apache License 2.0. See the repository [license](../../LICENSE). Compare the installed catalog before adopting a newer version.

[registered-e20.zip](../registered-e20.zip) is a synthetic regression input for the equipment EQ-007 at 90 kW. It contains a Standard EDWall-3D 1.1.0 CSV export, a training E04 0.1.0 envelope, a synthetic observation CSV and E11, a reviewed Audit E16, a training E17 with a 3D release payload, the three assessed projections, the Hub baseline and the operator delivery plan. The fixture contains no account database or session information. It is not a production assessment or a delivery to a customer.

The local integration reference uses EDWall Contracts 29bcff05d1b368df0672094b1342a603263f5036 and EDWall Audit 2a314629c4e712953c59027209843c7d57488743 as the base revisions. The integration test compares the installed catalog with the pinned copy and sends the Handover return payloads to the Audit intake. See [verification scope](../../README.md#verification-scope).
