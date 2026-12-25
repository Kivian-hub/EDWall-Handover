# Security notes

Handover is a local training-structural / synthetic workspace, not a production security certification. See [docs/THREAT-MODEL-HANDOVER.md](docs/THREAT-MODEL-HANDOVER.md) for the module threat model.

## Trust boundaries
- Server binds IPv4 loopback only (`127.0.0.1`) and stores state in local SQLite files selected by the operator.
- Pinned `--principal` and `--identities-file` are training conveniences; they are not authentication.
- `--auth-db` adds local cookie sessions: PBKDF2-HMAC-SHA256 passwords with per-user salts, random session tokens stored only as SHA-256, HttpOnly SameSite=Lax cookie, capability ACL re-read per request.
- Portable is a single HTML file with embedded synthetic data; its state is local browser state. It never requires a server.

## Known limitations / residual risk
- No TLS, SSO, external identity integration, rate limiting, CSRF token beyond SameSite, password reset or admin web UI; `admin` capability is reserved.
- HTML pages use a restrictive Content-Security-Policy; input values are HTML-escaped.
- Upload/import surfaces are deliberately bounded and synthetic (attachments text-only; import checks schema). Not tested against hostile production inputs beyond the local bounded fuzz evidence.
- The dispatcher module is not wired to the Server HTTP/UI and has no real recipient transport.
- No external vulnerability database was consulted; no claim of vulnerability-free status. Local dependency/SBOM notes are part of the EW-07 local evidence, not shipped in this source tree.
- Accepted EW-06 archives, `.local/` evidence and `legacy/` imports are outside this repository.

## Reporting
Report suspected issues privately to the project lead/owner. Do not include secrets, personal data or real project data in issues, logs or test fixtures.