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
