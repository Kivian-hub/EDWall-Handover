# Registered local receiver

The loopback Server can stage synthetic E04, E16 and E17 packages under an operator-controlled registration. E11 is accepted as a pinned dependency. Keep the policy, authentication database, and receiver state in the test workspace. Start the server with the project's rehearsal fixtures, --auth-db, and --receive-policy. The startup descriptor reports registeredReceive and the policy SHA-256.

The policy has schema (handover-local-receive/1), projectId, scope, and publications. Each publication has purpose and reference. Reference fields are projectId, packageId, revision, kind, and manifestSha256. Use one hash per identity and register the full dependency closure before launch. The policy project must match the startup register. A new policy takes effect at restart. Previously stored bytes are checked against that policy on subsequent operations.

Use a local session from /login. Assign only the capability needed for each account. Session cookies travel over IPv4 loopback. For POST requests send Origin equal to the receiver's origin and Content-Type application/json.

| Method and path | Capability | Result |
| --- | --- | --- |
| GET /receive | receive-stage | Registered project, scope, policy hash, and synthetic boundary |
| POST /receive | receive-stage | Technical staging receipt for the verified bytes |
| GET /receive/status | receive-read | Receiver descriptor for an independent status reader |
| POST /receive/status | receive-read | Current transfer status and any existing receipt |
| POST /receive/preview | receive-read | Staged revision, active revision and generation |
| POST /receive/activate | receive-activate | Activation receipt for the expected generation |

All POST bodies contain reference, purpose, and transferId. Staging adds requestId, envelope, and parents. An envelope contains base64 manifest and a files map of relative package paths to base64 bytes. Each parent entry has reference and envelope. Already staged parents can be omitted. Activation adds requestId, idempotencyKey, and expectedGeneration. Staging bodies are limited to 8 MiB and 128 supplied parents. Other POST bodies are limited to 4 KiB.

Activation is an explicit operation. An exact retransmission returns the existing staging receipt. Policy mismatch, unknown dependencies, altered bytes, and a stale activation generation prevent the corresponding operation. Technical receipts and customer decisions use separate flows.

The internal table is created in registered-receive.sqlite within the Server state directory. Stop the Server or use a consistent SQLite backup when copying it. Keep the matching policy and authentication configuration with the restore record. This receiver is intended for synthetic loopback rehearsals. Production identity, policy approval and hosted deployment require separate acceptance.

## Exact handover set and customer response

Add --delivery-plan to register an operator-controlled handover-local-delivery/1 plan. Its fields are schema, baselineSha256, inputs (the E04, E16 and E17 reference map), archive, archiveSha256, assessment and assessmentSha256. The archive and assessment are files next to the plan. The ZIP contains E20.json and exactly the members and hashes in that manifest. The assessment must cover the complete release scope and pin the three startup projections. Their upstream references must match the three configured transport publications.

| Method and path | Capability | Result |
| --- | --- | --- |
| POST /delivery/issue | delivery-issue | Freeze E20 once all three inputs are active |
| GET /delivery/package | delivery-respond, exact recipient ID | Download the issued ZIP |
| GET/POST /delivery/customer | delivery-respond, exact recipient ID | Open the customer form and submit E21 |
| POST /delivery/response | delivery-respond, exact recipient ID | Store one customer decision E21 |
| GET /delivery | delivery-read | Read the issued package evidence and any customer response |

Send JSON with packageSha256 to issue. To respond, send packageSha256, requestId, outcome and notes. The decision endpoints accept accepted, accepted_with_comments or rejected. Retrying the same response returns the original evidence. The E30 prepared status points to the ZIP hash, while the E30 acceptance status points to the independent E21 hash. The server records both in the receiver SQLite state.

After local sign-in, the named recipient can open /delivery/customer to download the protected archive and record one E21 decision in the browser. The route accepts a form bound to the exact E20 hash. On success it renders the recorded decision on the same page.
