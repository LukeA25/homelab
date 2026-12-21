# NOVA V2 Phase 1 · contracts, migration and recovery

**2026-12-21 UTC · Deployed at 9f513d0. Physical iPhone acceptance pending.** The companion preflight guide remains missing. Luke selected the Phase 0 recovery procedure and approved the staged builds and each live operation. The [Phase 0 manifest](PHASE_0.md#source-and-running-services) records the prior release.

The [build ledger](BUILD_STATUS.md) tracks the decisions and release gates. Source started at 2921d8d on nova-v2-phase-1. Use `git log --oneline 2921d8d..nova-v2-phase-1` for the complete change set. Preserve the branch before any CI sync of this shared deploy checkout.

## Decisions and ownership

- **Gateway and engine** share Python code and protocol 2. WebRTC and push-to-talk stay in the gateway. The engine retains post-session processing, calendar, deterministic events, reminders and delivery. A held engine writes only its maintenance heartbeat after schema verification. A normal migrated engine requires a matching recorded gateway revision and protocol on startup. It can continue deterministic work through a gateway outage. A heartbeat establishes process presence, not provider health or immutable image provenance.
- **Device scope** governs every exposed job. Originating device ID survives reconnect, a different device with the same grants cannot act for it. Voice requires the original conversation for approval. The model has no approval tool. Payload, read-back, device, conversation, operation, ID and expiry are bound. Consumption and job changes use one immediate transaction. V2 job and interaction APIs require an enrolled device. Restricted sessions omit profile and memory without their respective scopes. Shared credentials remain a V1 compatibility concern.
- **nova.db** owns approvals, bindings, interactions, jobs, request receipts, service heartbeats, replay and append-only transition history. Contention here buys atomic approval and job decisions. Execution stays in the existing worker, runner and engine. No additional queue service. A lost receipt after submission yields uncertainty. Reconcile by stable ID, never automatically repeat an external write. A failed or unknown calendar creation needs a calendar check before retry.
- **conversations.db** owns sessions, original turns, FTS, memory records, evidence, topics, revisions, outcomes and the profile and user-model projections. Profile edits remain explicit. The engine computes outside the transaction, checks projection revisions, then commits observations, search entries, summary, model and outcome together. The session queue owns memory retries. The gateway projects its status into jobs with a stable memory-session key. A short job may go directly to the confirmed final state between polls.
- **events.db** owns standing rules, their revisions and normalized signals alongside existing event, reminder and notification tables. Rule edits invalidate pending reminders. Planner reconciliation checks the input and claim before consuming a one-off and inserting its reminder together. Existing delivery state stays separate. No second outbox or parallel app scheduler.
- **Files and configuration** retain versioned persona.md and allowlisted nova-config.yaml. Deployment config owns credentials, budgets, endpoints, policy, protocol and release revision. Seed files are for empty state. No model-facing tool edits these trust controls. The provider adapters retain existing voice and reasoning paths. Embeddings remain disabled. Resource priorities run from interactive, tool, deadline, reasoning to maintenance. These are scheduling metadata, with existing loops still governing execution.
- **Data protection** keeps raw evidence and approval payloads in protected state. Operational audit filters fields and records IDs, status, timing and available model usage. The private state-change history and backups may contain personal material. Keep those owner-only and encrypted for retention. No new runtime credentials, authority to spend or public ingress.

## API contract

The gateway publishes schemas through FastAPI OpenAPI. Keep V1 paths and voice tool shapes for existing clients. Use the versioned routes below for new clients. Authenticate with an enrolled credential in the existing header, never a URL. Home uses its existing cookie on the NOVA origin, verified by nova-auth. Cookie writes require the exact HTTPS origin. Caddy exposes only snapshot, stream and cancellation through Home. Other V2 actions use the gateway. Responses use no-store and X-Request-Id.

| Method and path | Behavior |
|---|---|
| GET /api/v2/health | Public liveness and API version only |
| GET /api/v2/readiness | Authenticated revision, protocol, schema, engine freshness under 30 seconds, compatibility, hold and readiness. Unknown revision fails readiness. |
| GET /api/v2/capabilities | Scope-filtered owner, policy, effect, parameter schema and availability. Unknown means no positive check. Engine-dependent readiness indicates a matched engine only. |
| GET /api/v2/jobs | Consistent cursor and active jobs with recent final results. Timestamps are Unix seconds. Null progress means unknown. |
| GET /api/v2/jobs/{id} | Owner and scope checked. Missing and inaccessible jobs return 404. |
| GET /api/v2/jobs/stream | Server-sent job snapshots with sequence IDs. Resume via Last-Event-ID or cursor. On reset or transport loss, fetch a fresh snapshot. Replay retains 4,096 events. Clients ignore stale revisions. |
| GET /api/v2/interactions | Pending, unexpired, device-owned approval summaries and revisions |
| POST /api/v2/jobs/{id}/cancel | JSON revision and Idempotency-Key. Only outstanding approvals are cancelable. No promise to stop submitted remote work. |
| POST /api/v2/interactions/{id}/resolve | JSON revision and decision yes or no, with Idempotency-Key. UI can reconnect on the issuing device. |

Use a unique, stable key of 1–128 characters per intended mutation. Reusing it for another payload conflicts. An incomplete receipt stays unconfirmed. V1 room and scene POSTs accept the same header with request ID fallback. Tool dispatch uses provider call identity. V1 voice turn transport itself is not an exactly-once boundary. Keep V1 approval_required plus read_back for the voice adapter. ActionResult carries request_id, status, optional job_id, approval_id, result or typed error. Distinguish success, pending, needs_approval, conflict, unavailable, failed and outcome_unknown. Check status even on HTTP 200. V2 validation errors omit submitted values.

Jobs use queued, running, awaiting_input, awaiting_approval, retry_wait, succeeded, failed, canceled and outcome_unknown. Unknown is reconcilable. The gateway polls owned worker and approved runner IDs using bounded claims. It never resubmits the operation to infer status. Memory processing has its own bounded retry and startup recovery. Active and recent statuses enter scoped session bootstrap. Home displays elapsed time, latest status, waiting reason where available and the last three outcomes. No automatic audio or new push behavior.

EventSignal v1 carries source, occurrence, observed and received timestamps, authenticated principal and payload. Focus, Kuma and place transition adapters insert in the same transaction as their accepted state change. Unique source and occurrence suppress repeated signals. Payload data grants no permissions.

## Schema evolution after Phase 1

Physical tables for later features remain deferred under §8. Use the DomainRef contract of owner, kind, stable ID and positive revision. Add new schema versions without editing version 1 after release. Each future step needs a copy rehearsal, independent counts and rollback, and an explicit change of authority.

| Later migration | Owner and keys | Invariants |
|---|---|---|
| Generic event occurrences and delivery | Extend events.db events and notifications with source, occurrence, revision, due and expiry, claim and attempt. Link interactions in nova.db by job ID. | Unique source/occurrence and delivery channel key. Transactional event and outbox insert. Separate delivery evidence. |
| Goals and activity | NOVA goal ID, revision, effective interval and source-linked activity ID with observation time and confidence | Deduplicate by authoritative source and occurrence. Preserve historical scoring and links to Gym or Learning. |
| Tasks and commitments | NOVA ID, revision, status, due interval, optional calendar or Homework reference | Update by expected revision. Keep Homework and Calendar records authoritative. No second editable copy. |
| Places and visits | Place ID and revision, separate time-stamped evidence and derived visit ID, optional memory links | Explicit consent and retention before sampling. Unique source evidence. No raw tracks in operational logs. |

## Local verification

Use the [Phase 0 commands](PHASE_0.md#repeatable-baseline) with temporary DBs, Python 3.12 and clean frontend copies. No provider credentials required. Also run `node apps/dashboard/frontend/test_jobs.cjs "$DASHBOARD_DIST"` with Playwright and Chromium installed. It intercepts all network requests.

| Evidence | Outcome |
|---|---|
| Python pytest | 123 assistant, 12 ops-runner, 6 agent-worker, 10 Gym, 22 Learning, 4 Theology. All 177 passed. |
| bash scripts/nova-smoke.sh | Simulated Docker deployment guard, WAL backup fixture and 68 overlapping assistant tests passed. Existing deprecation warnings remain. |
| Node and browser | 10 Node tests passed. Gym mobile offline and sync checks passed. Mock Home reconnect, cancellation and streamed status passed at 390×844 and 1440×844 in Chromium. |
| Production builds | Dashboard, Finance, Guitar, Homework, Learning and Theology passed in temporary copies. Finance chunk-size warning remains. |
| Routing and packaging | Caddy adapt passed with private includes excluded. A formatting warning remains. Compose config --quiet passed for gateway, engine and auth. No container build or proxy reload. |
| Local latency | FastAPI TestClient, temporary DB, 20 running fixture jobs, 5 warmups then 100 sequential requests per path. Device identity p50/p95 3.63/5.06 ms, job snapshot 7.04/11.54 ms. No network, iPhone, load or voice latency inference. |

The rehearsal used read-only SQLite snapshots and private temporary directories. The final run restored 25 source files, applied and verified in 215 ms, repeated in 13 ms, then restored 26 files including the active marker. These timings exclude backup and maintenance. SQLite integrity, foreign keys, original records, observation source equality, projection history, reverse export and restored startup passed. A separate CLI run passed plan, two applies, verify, inspect and export-legacy. Temporary plaintext was removed.

| Store | Before and after | Added or mapped |
|---|---|---|
| auth/devices.db | 10 devices | Unchanged |
| nova.db | 8 approvals | Zero new jobs, receipts or bindings for historical decisions. Pending V1 approvals expire at migration. |
| conversations.db | 44 sessions, 357 turns, 342 FTS rows | 25 observations and 25 evidence links, 2 projections, 14 projection revisions including current values. The legacy inventory counted 13 archived files across all kinds including file-owned persona. |
| events.db | 104 events, 21 notifications, zero reminders and planner runs | Zero live rules. Populated rules, removal, one-off consumption and replay tested on fixtures. |

## Maintenance procedure

1. Recheck SSH by IP or console, disk space, DNS, authentication, active sessions, outstanding operations, version manifest and rollback image IDs. Reserve a longer window for both domains. Freeze CI sync and concurrent changes during the window. Record exact versions privately. Obtain separate approvals for each protected change, migration and release of delivery. Explain duration, impact, recovery and rollback before each. A gateway restart interrupts active voice. Auth, dashboard or proxy downtime can cut off app access.
2. Build from one clean reviewed commit with NOVA_REVISION set to the full Git SHA for gateway, engine and any required auth rebuild. Confirm image IDs and baked revision before service changes. Preserve previous images and Compose inputs. Check runner policy separately on the host. The old runner still allows Notify. Never use it or the worker to replace itself.
3. Under approval drain sessions and pause all writers, device administration and delivery. Create a **new full encrypted checkpoint** following [Phase 0 recovery](PHASE_0.md#backup-and-restore-procedure). Verify a separate restored copy, permissions, checksums, tables, history, configuration and logs. The retained Phase 0 database-only archive cannot substitute. Keep secrets and separate service state protected through their own recovery paths.
4. From the repository root in the assistant Python environment, run the following **only on private disposable copies**. Use a fresh standalone backup with no active writers. The rehearsal script copies its input again. The CLI refuses checkout data directories.

```bash
python -B scripts/rehearse-nova.py "$RESTORED_CHECKPOINT"
cd apps/assistant
python -B -m app.migrations plan --data-dir "$COPY"
python -B -m app.migrations apply --data-dir "$COPY"
python -B -m app.migrations apply --data-dir "$COPY"
python -B -m app.migrations verify --data-dir "$COPY"
python -B -m app.migrations inspect --data-dir "$COPY"
python -B -m app.migrations export-legacy --data-dir "$COPY" --output "$NEW_PRIVATE_EXPORT"
```

5. Compare counts against that day's checkpoint. Stop for any unexplained discrepancy. With migration approval, use the reviewed CLI against the offline live root for plan, apply, verify and inspect. The migration lock and per-store checksums allow interrupted work to resume with unchanged legacy inputs. A migrating marker, missing marker after schema changes or incompatible history blocks normal startup. Restore on changed inputs. The active marker switches both domains together. Never run V1 writers against this tree.
6. With approvals, start the matched gateway under maintenance isolation, then engine with NOVA_ENGINE_HOLD=1. Check schema 1, protocol 2, matching revision, compatible true, held true, ready false. No external actions or user traffic during this check. Verify auth compatibility, then release the hold separately with the same engine image and verify ready true. Check queue state, pending unknowns, reminders and delivery before reopening traffic. Apply dashboard, Caddy and manual-only runner changes under separate approvals. Verify /stacks, device-scoped discovery and the four previously missing automation tools.
7. Record images, commands, checks, errors and operator approvals in the ledger. Any mismatch, duplicate effect, lost evidence, scope failure or voice regression stops rollout.

## Rollback and user gate

**Before reopening writes**, stop the candidate processes with approval. Preserve the failed tree. Restore the verified complete pre-cutover checkpoint into a clean staging location, verify counts and permissions, and switch back to the prior images, configuration, proxy and dashboard together. Check SSH, sign-in, health and scopes before releasing work. Never delete the marker to force legacy mode.

**After new writes**, freeze again and retain both generations. Reverse export reconstructs profile, model, revisions, observations and active rules in a new directory. It does not downgrade databases, recover external actions or reproduce every original file. Reconcile newer sessions, revocations, decisions, pending requests, consumed rules, reminders and sent notifications before permitting any prior writer. Prefer a forward fix where rollback would lose data. Do not replay uncertain effects. Source-only rollback can return to 2921d8d in a separate checkout while automatic deploys remain suspended.

**Physical acceptance is ready to run.** On the enrolled iPhone open Home, start and end a basic conversation, briefly disconnect during memory processing, reconnect and confirm the same job and its final result without invented progress. Verify that a second device cannot see or cancel it. With disposable requests test cancellation, expiry and replay. Confirm authorized room read and a user-approved reversible light action, restore its setting and verify denial on restricted credentials. Check Home, Homework, Gym and voice still open. Record times, job IDs, actual observations and any errors. Prior DNS recovery only established reachability. Full A02, A04, A17 and A24 scenarios retain their later gates.

## Live release · 2026-12-21 UTC

| Service | Live image ID prefix | Verification |
|---|---|---|
| assistant and nova-engine | ec034bf08aa5 | Revision 9f513d0b99fc83ae9466c0a773ae9397dec773c0, protocol 2 and schema 1. Matched hold and release checks passed. Ready true after release. |
| dashboard | 6ecb13373a18 | Health and packaged Home job interface present. |
| Caddy | 4851e54a46b2 | Recreated with the existing image and current Caddyfile. Local TLS passed with the trusted root. Home redirected to sign-in and the V2 jobs route returned the expected typed 401 for an unauthenticated request. |
| ops-runner | ef4da5e3b62f | Authenticated stack listing verified Notify protected, engine routine, and worker and runner manual. |
| nova-auth and Notify | 234770a4a95b and c6fae04d3b45 | Existing images retained. Auth passed the direct health and unauthenticated Home checks. |

Verified retained encrypted checkpoint `~/nova-backups/nova-phase1-20261221T220155Z.tar.gpg`. SHA-256 `fa5c9c69536338127c858b0483d1c995ad0d4d0d786743f268b2d84380e6d578`. The older approved backup key was reused. The first attempt failed opening SQLite on the read-only mount after shutdown, and the old services recovered. A second pause copied the offline databases and journals before opening them. Decryption, checksums, copy migration twice, restore, and reverse export passed.

Live verification matched the checkpoint's 8 approvals, 52 sessions, 427 turns, 426 FTS rows, 108 events and 21 notification rows. The checkpoint contains 10 device records. The migration preserved 31 observations with their evidence and produced 18 projection revisions. No active automation rules were present. Populated rule behavior was tested in fixtures. After background work resumed, Notify's queue contained only expired, submitted and superseded records in the observed sample.

Earlier images are tagged under `nova-phase1-previous:<stack>`. The encrypted proxy sidecar retains the old Caddyfile and previous image manifest. The staged images were also tagged with their Compose names so a routine restart or permitted engine Compose change uses the verified image. Physical sign-in, voice, job replay and cancellation still require the iPhone test. Phase 2 stays behind that gate.
