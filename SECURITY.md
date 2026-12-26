# Security notes

Handover is a private pre-release / training-structural synthetic workspace, not a production security certification. See [docs/THREAT-MODEL-HANDOVER.md](docs/THREAT-MODEL-HANDOVER.md) for the module threat model.

## Trust boundaries
- Server binds IPv4 loopback only (`127.0.0.1`) and stores state in local SQLite files selected by the operator.
- Pinned `--principal` and `--identities-file` are training conveniences; they are not authentication.
- `--auth-db` adds local cookie sessions: PBKDF2-HMAC-SHA256 passwords with per-user salts, random session tokens stored only as SHA-256, `HttpOnly; SameSite=Strict` cookie, `POST /logout` with Origin check, capability ACL re-read per request.
- Portable is a single HTML file with embedded synthetic data; its state is local browser state. It never requires a server.

## Known limitations / residual risk
- No TLS, SSO, external identity integration, rate limiting, CSRF token beyond `Origin` + `SameSite=Strict`, password reset or admin web UI; `admin` capability is reserved.
- HTML pages (`/login`, `/collab`, decision entry, `/delivery/customer`) use restrictive Content-Security-Policy headers including `frame-ancestors 'none'` and `Referrer-Policy: no-referrer`; input values are HTML-escaped.
- Upload/import surfaces are deliberately bounded and synthetic (attachments text-only; import checks schema). EW-08 adds Origin-rejection, traversal-like-id, malformed/oversize import and pinned-ZIP-digest regression tests plus bounded extended fuzz; not a proof against all hostile inputs.
- Registered E20/E21/E30 server delivery routes require `edwall_contracts` and `tectum` (outside this tracked source tree).
- The dispatcher module is not wired to the Server HTTP/UI and has no real recipient transport.
- No external vulnerability database was consulted; no claim of vulnerability-free status. `SBOM.json` and `LICENSES.md` are tracked local metadata summaries; scan/fuzz/build evidence is outside the tracked tree.
- Accepted EW-06 archives and `.local/` evidence are outside this repository; `legacy/impact-1.2` (70 tracked files) is preserved read-only as historical training material.

## Reporting
Report suspected issues privately to the project lead/owner. Do not include secrets, personal data or real project data in issues, logs or test fixtures.
