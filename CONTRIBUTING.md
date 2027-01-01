# Contributing to Handover

- Use only synthetic data. Do not add secrets, tokens, credentials, absolute machine paths, real working data or local evidence.
- Keep `.local/` and `release/` untracked. Preserve `legacy/impact-1.2` and its original license terms for regression tests. The owner keeps earlier acceptance records separately.
- Regenerate the file inventory with `python -B scripts/generate_sbom.py`. Run tests from the repository root with `PYTHONPATH=src python -B -m pytest -q src/tests` for the standalone scope. Run the [integration suite](README.md#verification-scope) with the installed dependencies for changes to registered delivery or cross-module exchange.
- Run `python -B scripts/check_repository.py` (validates required files, JSON, links, issue templates, and SVG XML).
- If a change touches the UI, check Spatial Studio in Light, Dark and Auto (OS), preserve EN/RU parity, and recheck desktop zoom and keyboard navigation and `@media print`; never claim product acceptance or publication.
- CI is read-only and has no deploy/publish jobs. Do not add network publishing or remote operations to these checks.
- License: Apache-2.0 (see LICENSE/NOTICE). Confirm ownership with the project lead before external distribution.

## Community files
- Issue templates and PR template live under `.github/`. Report conduct concerns per [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md); general help is in [SUPPORT.md](SUPPORT.md).
- [CODEOWNERS](.github/CODEOWNERS) uses `@Kivian-hub`.
