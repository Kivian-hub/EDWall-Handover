# Contributing (local training candidate)

- Use only synthetic data. Do not add secrets, tokens, credentials, absolute machine paths, real working data or local evidence.
- `.local/`, `release/`, `legacy/` and internal planning files are intentionally untracked. Accepted EW-06 evidence stays outside this Git history.
- Run tests from the repository root with `PYTHONPATH=src python -B -m pytest -q src/tests` (51 passed on the prepared candidate).
- If a change touches the UI, keep EN/RU and light/dark behavior and recheck 390px emulation; never claim product acceptance or publication.
- CI is read-only and has no deploy/publish jobs. Do not add network publishing or remote operations in this local candidate.
- License: Apache-2.0 (see LICENSE/NOTICE). Confirm ownership with the project lead before external distribution.