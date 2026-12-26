# Handover threat model — EW-08 local candidate

Scope: local training-structural Handover source and its synthetic Portable/Server outputs. This is a module contribution to the EDWall EW07-SEC-THREAT-01 task; the central reviewed system threat model is outside this repository. No claim of production security certification is made.

## Assets
- Synthetic decision history and append-only withdrawal records in the scoped SQLite store.
- Local auth database: user salts, PBKDF2 password hashes, session token hashes, capability lists.
- Collaboration SQLite state (attachments text, jobs, imports) and operator-selected data directory.
- Portable single HTML with synthetic demo fixtures; browser view state is local only.
- Build/release tooling and evidence outputs (outside the tracked repository).

## Trust boundaries
- Browser / Portable file <-> local HTML (no server, file://, no external URLs).
- Browser <-> local Server on IPv4 loopback 127.0.0.1; no TLS, no LAN binding in the product Server.
- Server <-> operator-supplied SQLite state and auth DB (filesystem permissions are the operator's responsibility).
- Operator/CLI <-> pinned training identity, identities-file, or cookie session; only auth-db is an authentication mechanism.
- Build inputs from pinned local CT-3 archive and synthetic fixtures -> Server bundle; not a network fetch.

## Threats and mitigation status
| Threat | Current mitigation/evidence | Residual risk |
|---|---|---|
| Forged principal via request header | In auth-db mode X-EW05-Principal is ignored; no-cookie decisions 401; spoof check PASS in EW-06 ATLAS. | identities-file/pinned modes are training-only and not authentication. |
| Credential/session theft | PBKDF2-HMAC-SHA256 (120k, per-user salt), random session tokens stored as SHA-256, `HttpOnly; SameSite=Strict` cookie, `POST /logout`, session expiry and live revocation tested. | No TLS on loopback; no secure cookie without TLS; host-local malware/OS access out of scope. |
| CSRF | POST Origin checked by local Server app; `SameSite=Strict` cookie; `POST /logout` requires Origin. | No per-request CSRF token beyond Origin + `SameSite=Strict`. |
| Unauthorized decisions/withdrawals | Capability ACL read/decide/approve-exception/withdraw; author cannot approve own exception; reader 403, reviewer allowed; checked on shipped 0.6.0. | admin capability reserved without admin endpoints; no SSO. |
| Lost update / concurrent writers | Optional expectedGeneration compare-and-set, SQLite BEGIN IMMEDIATE, stale 409; tests include concurrent one-winner. | Clients that omit expectedGeneration keep legacy last-writer semantics. |
| Hidden decision mutation | Append-only decision_history + decision_withdrawals; original bytes retained, effective_history excludes withdrawals; withdrawal idempotency/conflict tests. | No full external audit/journal signing. |
| HTML injection/XSS | Values HTML-escaped; restrictive CSP (`frame-ancestors 'none'`) and `Referrer-Policy: no-referrer` on `/login`, `/collab`, decision entry, `/delivery/customer`, and Portable. | Inline styles only; no audit claim for all browser edge cases. |
| Oversized or malformed requests | Bounded JSON/form sizes, JSON format validation, bounded upload name/body lengths. | Bounded fuzz smoke only; not proof against resource exhaustion. |
| Path traversal via collab attachment IDs | IDs generated server-side; files not read from arbitrary path. | Operators must protect data directory. |
| Local backup/update rollback | build_pair hash-verified program+data restore; EW-05 lineage drill PASS. | No fresh 0.6->0.5 rollback; backup confidentiality/integrity outside tooling. |
| Supply chain | Standard library runtime, no external runtime packages for source; dependencies are development only; SBOM generated locally. | Bundled CT-3 code and dev dependencies need offline license/vulnerability review; no offline vuln DB available. |

## Residual risks / non-claims
- Local authentication is training-mode only, not SSO; no password reset, lockout or multi-factor. No TLS.
- No production deployment, network-facing hardening or independent security review is claimed. No external vulnerability feeds were consulted.
- Dispatcher module is not wired to Server transport. Production receive/publication remains out of scope.
- The html UI has no claim of WCAG certification; axe/AT evidence status is recorded separately in EW-08 evidence.

## References (local evidence outside repo)
- EW-06 canonical release record (Handover 0.6.0): archive a0031efd…, record 68c692b8….
- EW-06 ATLAS reports and role checks; EW-07 fuzz report; EW-07 SBOM/SBOM license summary; EW-07 secrets scan and CI reproducibility report.

## EW-08 validation additions
- Five security regression tests cover cross-origin cookie-auth POST rejection, database-only attachment/job ID lookup, malformed/oversize/ZIP-like import rejection and the pinned CT-3 ZIP digest check before opening the archive.
- Extended fuzz 20,000 iterations across validate_inputs/read_submission/read_handover JSON/form; no findings.
- Residuals: no CSRF token beyond Origin + `SameSite=Strict`; no TLS/SSO; no offline vulnerability database assessment. `POST /logout` is Origin-guarded.
