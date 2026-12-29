# Security notes

Use sample data for local evaluation. The [threat model](docs/THREAT-MODEL-HANDOVER.md) describes the limits of this build. Production security remains uncertified.

## Trust boundaries
- Server binds IPv4 loopback only (`127.0.0.1`) and stores state in local SQLite files selected by the operator.
- Pinned `--principal` and `--identities-file` are training conveniences; they are not authentication.
- `--auth-db` adds local cookie sessions: PBKDF2-HMAC-SHA256 passwords with per-user salts, random session tokens stored only as SHA-256, `HttpOnly; SameSite=Strict` cookie, `POST /logout` with Origin check, capability ACL re-read per request.
- Portable is a single HTML file with embedded synthetic data; its state is local browser state. It never requires a server.

## Known limitations / residual risk
- No TLS, SSO, external identity integration, rate limiting, CSRF token beyond `Origin` + `SameSite=Strict`, password reset or admin web UI; `admin` capability is reserved.
- HTML pages (`/login`, `/collab`, decision entry, `/delivery/customer`) use restrictive Content-Security-Policy headers including `frame-ancestors 'none'` and `Referrer-Policy: no-referrer`; input values are HTML-escaped.
- Attachments are limited to text. Imports check the schema. Local tests cover rejected origins, invalid identifiers, oversized and malformed files, and mismatched archive checksums. These tests cover a limited set of inputs.
- Registered deliveries, customer replies and status updates require `edwall_contracts` and `tectum`. Install edwall-contracts 0.1.4 from a separately authorized source for those operations. The public Server archive includes neither library. Local review, attachments and job history use only the Python standard library.
- The dispatcher module is not wired to the Server HTTP/UI and has no real recipient transport.
- No external vulnerability database was consulted; no claim of vulnerability-free status. `SBOM.json` and `LICENSES.md` are tracked local metadata summaries; scan/fuzz/build evidence is outside the tracked tree.
- Earlier acceptance archives and local test evidence are held separately. Keep `legacy/impact-1.2` read-only.

## Reporting
Report suspected issues privately to the project lead/owner. Do not include secrets, personal data or real project data in issues, logs or test fixtures.

## Workstation evaluation

Use an IT-approved local folder, individual test accounts and synthetic records. Keep monitoring and endpoint protection enabled. When blocked, preserve the rejection time and redacted message for IT. Never request broad exclusions. Compare the exact file and SHA-256 with an independently approved release record before use. Windows application builds are unsigned.

Keep the data directory and account database with all sidecars after shutdown. Replay the same register and check the decision history. A receipt or completed calculation cannot authorize a customer delivery. Reopen the review packet before loading its discussion.

For recovery, keep an untouched backup. Restore a separate copy, verify the original version, a known record and access rights, then obtain approval before switching. Review downloaded reports, browser storage and remaining files with the data owner. Follow retention rules even after uninstall.

## Проверка на рабочем месте

Используйте согласованную с ИТ локальную папку и учебные данные. Проверьте имя файла, версию и SHA-256 по одобренному перечню. Программы EDWall для Windows без подписи. При блокировке сообщите в ИТ время и обезличенный текст ошибки. Не отключайте защиту или мониторинг. Храните резервную копию отдельно. Перед заменой проверьте восстановление на копии, контрольную запись и права. Согласуйте сроки хранения выгрузок, журналов и данных браузера с владельцем данных.
