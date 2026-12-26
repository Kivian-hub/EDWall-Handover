# Contributing (private pre-release / training candidate)

- Use only synthetic data. Do not add secrets, tokens, credentials, absolute machine paths, real working data or local evidence.
- `.local/` and `release/` are intentionally untracked. `legacy/` (70 tracked files under `legacy/impact-1.2`) IS tracked read-only for historical regression reproducibility and must not be modified or relicensed here. Accepted EW-06 evidence stays outside this Git history.
- Run tests from the repository root with `PYTHONPATH=src python -B -m pytest -q src/tests` for the standalone scope. Run the [integration suite](README.md#verification-scope) with the installed dependencies for changes to registered delivery or cross-module exchange.
- Run `python -B scripts/check_repository.py` (validates required files, JSON, links, issue templates, and SVG XML).
- If a change touches the UI, keep **Atlas Light** as default with Dark and Auto (OS) working, preserve EN/RU parity, and recheck 390px emulation and `@media print`; never claim product acceptance or publication.
- CI is read-only and has no deploy/publish jobs. Do not add network publishing or remote operations in this private pre-release candidate.
- License: Apache-2.0 (see LICENSE/NOTICE). Confirm ownership with the project lead before external distribution.

## Community files
- Issue templates and PR template live under `.github/`. Report conduct concerns per [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md); general help is in [SUPPORT.md](SUPPORT.md).
- [CODEOWNERS](.github/CODEOWNERS) uses `@Kivian-hub` (aligned with the repository owner; repos remain private for now).
