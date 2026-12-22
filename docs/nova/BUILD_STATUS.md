# NOVA V2 build status

## Phase 0 plan · 2026-12-21

Baseline on main at 7a3ca827e3f1bb09592ac4ef643fa29af9a88d43. Only the V2 specification and December 20 implementation decisions were untracked on entry. Preserve both. Follow §8 and Appendix B of the V2 specification. The work order stops before Phase 1.

1. P0-01 Compare source, images, effective tools and policy. Trace routes, stores, dependencies and callers.
2. P0-02 Run existing isolated tests and builds. Measure capacity and rehearse a consistent SQLite backup and restore in scratch space.
3. P0-03 Diagnose resolver, boot, independent access, authentication and monitoring. Require separate approval before changing live infrastructure.
4. P0-04 Check Actions, collect phone observations where possible and document ownership, risks, decisions and acceptance criteria.
5. P0-05 Add lightweight smoke, backup and deploy protection checks. Repeat checks, report gaps and review the exit gate with Luke.

No feature implementation, production migration, deployment, public exposure or paid provider call in this plan.

## Phase 0 handoff

**GO for isolated Phase 1 development.** No remaining Phase 0 finding prevents local work on contracts, migration design or tests against disposable databases. Luke confirmed independent access and approved ADR 0001. [Runtime differences and recovery steps](PHASE_0.md) are recorded. The retained backup passed verification. **Production migration and rollout remain blocked.** Phase 1 may close with a documented blocked rollout under §8. No implementation or deployment is authorized by this assessment.

**Source and impact.** The baseline was also origin/main. The local commit is titled `Record NOVA V2 Phase 0 audit and guard backups and deployments`. Locate it with `git log --all -1 --format=%H --grep='^Record NOVA V2 Phase 0 audit and guard backups and deployments$'`. AGENTS.md and CHANGELOG.md describe the operating change. scripts/deploy.sh now restricts auto-deploy to the eight routine stacks, lists Gym for manual handling and fails on a missing diff base. No app, API, schema or data owner changed. Luke approved a local encryption key for backups only. No service permissions changed. No push or deployment. The self-hosted main sync resets this checkout, so preserve local commits before syncing.

**Operations.** Luke approved the Pi-hole start and bridge reconnection separately. The same image 8ea95136e7c8 is healthy. Both DNS paths were verified and Luke loaded example.com and NOVA Home on the iPhone with Tailscale DNS back on. No other runtime change was applied by the agent. Follow the [DNS rollback procedure](PHASE_0.md#dns-and-independent-recovery) under fresh approval. For source rollback revert the Phase 0 patch in isolation and suspend automatic deploys until the routine-only guard is restored. There is no data migration to reverse.

### ADR 0001 · Preserve existing service boundaries

Accepted by Luke on 2026-12-21. Keep WebRTC, gateway/engine isolation, scoped capability dispatch, device checks, worker and runner contracts, domain app authority and dashboard telemetry. Extend the durable scheduler and Focus-aware outbox in place. Migrate knowledge and standing rules incrementally with a single writer per record. Retain raw evidence and versioned recovery. A rewrite or second scheduler would duplicate delivery and complicate rollback. Shared source with separately deployed images requires compatibility checks before each cutover. Reserve a verified checkpoint, dry-run counts, idempotent rerun and prior-image rollback for each migration. This decision grants no production permissions.

### Requirements and acceptance ledger

Each row tracks a distinct gate. All automated evidence here is local. Existing CI runs only the deploy workflow. Image IDs and source paths are in the [audit matrix](PHASE_0.md#source-and-running-services).

| Requirement / issue | Status | Evidence and acceptance |
|---|---|---|
| §8 Phase 0 item 1 P0-01 inventory | code verified | Compose, Caddyfile, registry, sessions, events, runtime image comparisons and data map audited. Gateway/engine and runner divergence reproduced. |
| §8 Phase 0 item 2 P0-02 restore and tests | code verified | scripts/nova-backup.py and scripts/test_nova_backup.py. Verified four DBs and 25 files restored privately. 153 existing pytest tests, five Node files, Gym browser test, three additional parsers and six web builds passed. A separate retained database-only archive passed decryption and isolated verification. See [recovery steps](PHASE_0.md#retained-database-backup). |
| §8 Phase 0 item 3 P0-03 DNS | device accepted | Host TCP/UDP and LAN checks passed after the two approved operations. Luke confirmed public and private access on iPhone. |
| §8 Phase 0 item 3 P0-03R recovery / A24 | in progress | Luke confirmed independent access. Boot ordering, physical firmware check, monitor coverage and full host restore need a local maintenance window. |
| §8 Phase 0 item 4 P0-04 audit and decision | code verified | ADR above accepted. No failed GitHub run located. Need a specific run to investigate further. Companion guide unavailable. |
| §8 Phase 0 item 4 P0-04D phone / A01, A05 | in progress | Home reachable. No measured cold voice latency, transcript clipping, animation, authenticated sub-app or alert observations yet. |
| §8 Phase 0 item 5 P0-05 safeguards / A17 | code verified | scripts/check-nova-deploy.sh and scripts/nova-smoke.sh passed. Fake Docker reproduced policy gap before patch. No deployed revision. |

### Phase 1 gates

| Issue and status | Blocks | Required evidence |
|---|---|---|
| P0-02 checkpoint · in progress | Any production migration | Take a fresh protected checkpoint of every affected store and file with writers paused under approval. Verify a separate recovery copy, repeat migration on fixtures, compare counts and evidence, test rollback and name the single writer. The retained database archive is consistent per database only. |
| P0-06 runner drift · blocked | Reliance on live runner policy and protected operations | The current runner permits Notify and protects the engine. Reconcile the effective allowlist, test approval binding, and verify on the host after a separately approved manual rollout. Until then apply the stricter restrictions. |
| P0-08 shared release · blocked | A shared change reaching production, including an engine-only auto-deploy | Verify a compatible gateway/engine pair, auth dependencies, schema versions and rollback. Require approval before any protected change. Recheck the four missing tools in an authorized session after rollout. Keep work local while a push could deploy an incompatible engine. |

### Follow-up that can wait

| Issue | When to revisit | Acceptance |
|---|---|---|
| P0-03R / P0-07 DNS and power · in progress | Before any Pi-hole recreation, networking or boot work, with a local maintenance window. Complete resilience drills in Phase 7. | Reconcile LAN and tailnet bindings, missing environment file and live records. Verify firmware recovery, external monitoring, SSH, DNS and login across an approved restart. Review the missing preflight guide if available. |
| P0-04D / P0-09 phone · in progress | Capture before changes to the affected experience. Phase 2 for apps and push, Phase 3 for voice, Phase 8 for native. | Open Homework and Gym, record alert origin, duplicate and Focus behavior. Time cold voice, transcript accuracy and animation. Phase 1 still requires its own reconnect, status and scoped action acceptance. |
| P0-10 delivery and memory · not started | Phases 2–4 | Verify Gym and Homework share one outbox and app, deny unscoped access and distinguish skipped, unchanged, written and failed memory passes. |
| P0-11 CI and recovery · not started | Phase 7, or sooner on a concrete failed run | Inspect the failing run if supplied. Pin build inputs, track image provenance, address tracked dependencies and Finance readiness, protect local work, exercise staged rollback and establish recurring off-host backups and key recovery. |

### Closeout verification · 2026-12-21 UTC

- Verified the encrypted database archive from disk in a new temporary directory. Its four checksums, SQLite integrity and foreign key checks passed. The restored counts match the [audit](PHASE_0.md#backup-and-restore-procedure). The archive and separate key are on the same host. No full-host recovery is claimed.
- Review found the original path check rejected a safe temporary destination under an empty sandbox .git mount. The backup helper now recognizes Git HEAD files and worktree markers. Added tests for refusing repository, worktree, source and existing destinations, owner-only modes and database-only output. The deploy simulation also checks Gym and zero calls on a missing diff base.
- Re-ran Bash syntax checks and `bash scripts/nova-smoke.sh` including the deploy guard, backup fixture and 48 assistant tests. Full reruns using the [baseline commands](PHASE_0.md#repeatable-baseline) passed all 102 assistant and 9 ops-runner tests. The 48 smoke tests overlap the full suite. Existing deprecation warnings remain. No frontend or application code changed during closeout.

Phase 0 closed for local development. Live gates carry forward below.

## Phase 1 plan · local development from 2921d8d

Work on nova-v2-phase-1. In sequence, guard paired releases, add typed contracts, harden approvals, introduce migrations, connect durable jobs, migrate memory and rules, expose scoped APIs, integrate Home, align the runner and rehearse recovery. Record commits by P1 ID with `git log --oneline --grep='^P1-'`. No deployment or production migration authorized.

ADR 0002. Use nova.db for atomic job and approval transitions, conversations.db for memory beside evidence, events.db for rules beside reminders. Accept bounded SQLite contention to avoid distributed writes. Keep explicit persona and allowlisted settings as files. Move memory and rules together only under separately approved maintenance. Bind jobs and decisions to the originating device. Add a small Home status view and hold shared-source engine releases. Use Phase 0 recovery notes in place of the unavailable preflight guide.

| ID | Milestone | State | Local evidence |
|---|---|---|---|
| P1-01 | Hold shared engine releases | code verified | 102 assistant tests and simulated deploy matrix passed. |
| P1-02 | Define scoped contracts and injectable voice providers | code verified | 13 contract, pipeline and live tests passed. Embedding disabled. |
| P1-03 | Bind approval consumption to device, payload and expiry | code verified | 104 assistant tests passed. Existing cross-device proposal visibility test now requires denial. |
| P1-04 | Gate startup on versioned offline migrations | code verified | 9 migration and API tests passed including interruption, resume and checksum mismatch. Legacy import follows in P1-06. |
| P1-05 | Track jobs, replay, claims and uncertain handoffs | code verified | 107 assistant tests passed including concurrent approval, idempotency, expiry and worker reconciliation. |
| P1-06 | Migrate personal evidence and automation rules behind cutover marker | code verified | 14 targeted tests passed including real-shaped fixtures, revision conflict and consumed one-off replay. |
| P1-07 | Expose authenticated job streams, interactions and readiness | code verified | 113 assistant tests passed. Includes replay, origin, revoked device and duplicate cancellation checks. |
| P1-08 | Show reconnecting job status and cancellation in Home | code verified | Dashboard TypeScript and production build passed. Chromium with intercepted requests passed at 390 and 1440 px. Caddy and physical device pending. |
| P1-09 | Enforce trusted stack limits and paired builds at execution | code verified | 11 runner tests including stale overrides, manual-only recheck and changed image denial. Simulated deploy guard passed. |
| P1-10 | Rehearse recovery and enforce scope and release checks | code verified | 123 assistant and 12 runner tests passed. Two applies, restored snapshots, CLI and reverse export verified. Live acceptance blocked. |
| P1-11 | Paired production cutover and host acceptance | deployed | Live at 9f513d0 on 2026-12-21 UTC. Verified full checkpoint, offline migration, matched images, dashboard, TLS route and runner policy. |
| P1-12 | iPhone reconnect, status, cancellation and scoped light action | device accepted | Luke saw the memory job complete in about 15 seconds and saw completion without a refresh after toggling Tailscale. Luke canceled a waiting coding request from Home. The gateway recorded the job as canceled and the approval as denied. The iPhone voice light action worked. The computer could not see the iPhone jobs in Home. |

### Phase 1 evidence · 2026-12-21 UTC

**Local implementation and rehearsal verified. Stop before production and Phase 2.** The [implementation and recovery record](PHASE_1.md) contains the API, data ownership, commands, before/after counts, latency, rollback and physical acceptance sequence. No services were deployed or migrated. The [Phase 0 runtime manifest](PHASE_0.md#source-and-running-services) remains the last observation. P0-03R/07 power and DNS resilience, P0-04D/09 field checks and later P0-10/11 work remain open.

| V2 reference and milestone | Local commit | Main implementation and verification | Deployment and user observation |
|---|---|---|---|
| §2, A17 · P1-01 | da52187 | scripts/deploy.sh and check-nova-deploy.sh, fake Docker | Blocked P1-11 |
| §2.2 · P1-02 | cdd7e3f | assistant contracts, providers, registry, test_contracts, test_registry, test_pipeline, test_live | Blocked P1-11/12 |
| §2.2 · P1-03 | 293246a | approvals, dispatch, audit, test_approvals, test_dispatch, test_api | Blocked P1-11/12 |
| §2.1, A04 · P1-04 | 7f94750 | migrations, store, test_migrations | Copy only |
| §2.3, A02/A24 · P1-05 | 7f48ca6 | jobs, tools, worker_client, test_jobs | Blocked P1-11/12 |
| §2.1, A04/A06 · P1-06 | b091e63 | knowledge, legacy, sessions, automations, planner, test_migrations, test_engine, test_automations | Copy and fixtures only |
| §2.2–3 · P1-07 | 2bf60cd | v2, signals, monitoring, notifications, planning, test_v2 | Blocked P1-11/12 |
| §2.3, A02 · P1-08 | 53dc496 | dashboard WorkStatus, Caddyfile, frontend/test_jobs.cjs | Simulated Chromium only |
| §2.2, A17 · P1-09 | d2c41c7 | ops-runner app/main.py and test_ops | Blocked P1-11 |
| §8 Phase 1, A24 · P1-10 | d5d67ec | scripts/rehearse-nova.py, nova-backup.py, paired release and scope tests, updated smoke suite | Temporary copy only |

The isolated Python baseline increased from 153 to 177 passing tests. All 10 Node tests, six frontend builds, Home and Gym browser checks passed. The 68 assistant smoke tests overlap the full suite. Caddy adaptation excluded private includes. No external provider behavior, image rebuild, authenticated production flow, HA effect, actual iPhone reconnect or rollback of post-cutover live writes was tested. No push or Phase 2 work.

### Follow-up iPhone observation · Phase 3 continuity (A02)

After ending a voice conversation and starting another, Luke asked if NOVA could access what they had just discussed. NOVA initially said no. When explicitly asked to check its context, it retrieved the prior discussion. The host inspection during this follow-up still showed the Phase 0 gateway and engine images. Recent summaries completed 12–29 seconds after the sessions ended. The successful lookup shows the conversation was retrievable at that point. It does not establish whether the summary was ready when the second session started or which retrieval path supplied it.

Add this wording to Phase 3 acceptance. Test “Do you have access to what we were just talking about?” both while the prior summary is pending and after it is ready. With an authorized device, NOVA should check available context or history before answering, recall the topic if available, and describe a pending or unavailable result accurately. The Phase 1 job, reconnect and cancellation checks need their own observations on the deployed release.

### Approved production cutover · 2026-12-21 UTC

Luke approved the staged builds, writer pause and checkpoint, migration, paired service start, engine hold release, dashboard, Caddy and runner updates. Host acceptance passed and P1-11 closes the Phase 1 rollout checks for P0-02, P0-06 and P0-08. The [live release record](PHASE_1.md#live-release--2026-12-21-utc) lists image IDs, checkpoint, migration counts and rollback inputs. P1-12 device acceptance passed for the Phase 1 work order. Phase 2 is ready to plan.

## Phase 2 plan · 2026-12-21

Branch nova-v2-phase-2 from 32e4e2b. Keep Phase 1 live during local work.

1. P2-01 Inventory the 36 capabilities and app contracts. P2-02 exercise reminder controls through dispatch and verify runtime separately.
2. P2-03 Serve Gym inside Home alongside the other five sections. Keep the legacy phone origin until drafts and queued workouts are reconciled.
3. P2-04 Select one iPhone in Home and centralize Homework and Gym sends. Internships stays separate. P2-05 follow existing SSH Focus reports, hold stale deliveries and add interaction cards.
4. P2-06 Homework controls and deterministic checks. P2-07 Investments and app-local Finance tools. P2-08 approved single calendar edits, Gym and Guitar. P2-09 TV telemetry.
5. P2-10 Stage adapters, routing and delivery separately. Require verified offline restores, explicit operations approval and device evidence before exit.

### Phase 2 local candidate

**Source** P2-01 through P2-09 have local changes. The registry grew from 36 to 63 handlers. The four reminder tools existed at baseline. Dispatch now returns reminder bodies and accurate removal feedback. Home adds the missing Gym path, phone selection, Focus status and occurrence-bound intention cards. See [interfaces, upgrade and rollback](PHASE_2.md). Internships remains independent. Homework estimates use PATCH. Finance supports manual entries, assignments, projections and name rules. Calendar changes exclude recurring and invited events. Guitar uses the existing last-practiced field. Gym writes sets and weights against the latest journal revision. No independent wake schedule endpoint was found. Defer scheduling to Phase 5.

**Automated evidence** 138 assistant tests passed, including scope isolation across six sections, dispatcher parity, schema 1 to 2 upgrade and rerun, concurrent release, stale and duplicate decisions, Focus and scoped enrollment, missing sensors and calendar fixtures. The smoke suite passed including its overlapping assistant subset, simulated deploy guard and fixture backup restore. Ten Gym Python tests, Gym training and worker scope checks, one fixture suite each for Homework, Finance and Notify, and isolated production builds of Home, Homework and Finance passed. The old Investments render threw a null quantity toLocaleString error with fixture holdings. The updated render passes loading, empty, failure and incomplete holdings cases via node test-investments.mjs. The original phone failure remains unconfirmed. Fresh Finance imports failed against plaid-python 49.0.0 and 48.2.0. The isolated fixture passed on pinned 38.0.0. No external Plaid, iCloud or push operation was tested.

**Deployment** P2-10 pending. No push, live migration, provisioned secret, container action or Caddy reload. Verify the full retained checkpoint and isolated rehearsal before the release. Test Caddy adaptation and actual routes, verify release IDs, registry availability, journal sync and phone grants. Recheck Finance provider compatibility before enabling real refresh. Network counters cover the dashboard namespace only. Focus release waits for the next engine poll.

**Device evidence** Pending. Test the installed Home app with selected iPhone, laptop access without fan-out, Gym sync and drafts, Homework and Gym taps, Focus hold and single relevant release, expired and completed items, intention cards and voice handoff. Verify spoken gym rule, dated reminder and dated plan creation and cancellation against storage, approved disposable app edits, denied cross-device actions, Investments render, TV health parity, lights, jobs and voice reconnect. Keep the legacy Gym origin until confirmed safe. Phase 2 exit remains open.

**Phase 2 live staging** The gateway and engine run revision 493b5bb with schema 2. The engine is held pending iPhone selection. Updated Home routing and app containers started. Unauthenticated Home and all six app paths returned 401. The encrypted checkpoint `~/nova-backups/nova-phase2-20261221T232112Z.tar.gpg` passed decryption, isolated SQLite integrity and foreign-key checks. Two migration applies and schema verification passed on a restored copy before the live apply. The configuration sidecar also passed decryption. Initial iPhone selection failed because the client required `navigator.standalone` to be an own property. Notify now accepts the inherited property, still requires installed mode, and serves the updated script on Home. The regression test passed. Phone enrollment and delivery remain pending.

The iPhone accepted enrollment after the Notify fix. The user observed that the notification control wraps on the phone and did not consider it a blocker. Host checks confirmed the primary device was active with Home, Homework and Gym grants and a fresh Focus report. The engine resumed on revision 493b5bb, protocol 2 and schema 2. Readiness reported true with 63 registered capabilities. Actual notification delivery and the remaining device checklist are pending.

The iPhone accepted a reminder with Focus off. Both Focus transitions reached NOVA during the second trial. The second reminder was scheduled about an hour later than intended, so it was still pending when Focus turned off. Relative reminders now use a delay calculated by the gateway. The user also confirmed Gym, Investments, CPU, RAM and SSD reporting. The Dashboard now samples the media hard drive through a dedicated read-only directory and exposes it alongside the SSD.

**Device acceptance update · 2026-12-22 UTC.** The user repeated the relative reminder test after the fix and received the iPhone notification after turning DND off. The user also confirmed NOVA could report the media hard drive. These checks pass alongside the earlier Finance Investments, Gym, CPU, RAM and SSD checks. App-specific push links and the other device checks remain open.

**App links accepted · 2026-12-22 UTC.** On the selected iPhone, Luke tapped both queued samples and confirmed they opened Homework and Gym under NOVA Home. Luke also confirmed the Gym navigation Home button returned to NOVA Home. The sample notifications tested delivery and routing. Cancellation of real homework reminders after assignment completion remains a separate check.

**Homework reminder accepted · 2026-12-22 UTC.** Luke received the scheduled homework reminder after DND cleared and then completed the assignment. The live outbox recorded one accepted submission. The 8 p.m. Central check found zero open assignments due that night and canceled the 10 p.m. and 11 p.m. checks. This verifies delivery after Focus and suppression of later reminders after completion. The separate case of completing an assignment while its first notification is held in the queue remains covered by the automated recheck test.

## Phase 3 · memory, continuity, voice and text

Local branch nova-v2-phase-3 from 3d988e9. P3-01 restore and migration safety,
02 durable threads, 03 structured knowledge, 04 extraction, 05 shared recall,
06 text and switching, 07 corrections and deletion, 08 first audio, 09 usage,
10 completion events, 11 import, 12 retrieval benchmarks. Keep Phase 2 online.
Exit requires separate automated, deployment and physical evidence including A01–A04.

### Phase 3 local candidate · 2026-12-22 UTC

**Source** — [Phase 3 runbook](PHASE_3.md). Schema and protocol 3 retain Phase 1 and 2 checksums. Threads resume within 15 minutes on the same authorized device. Both voice models receive saved turns and pending summary status. Home adds streaming text, history, Memory and Usage. The importer is host-only. The stronger route has a $5 monthly allowance within the existing voice-budget check. These are candidate defaults.

**Automated** — 155 assistant tests passed including a two-second simulated reconnect, actual live payload construction with a fake provider, grouping text turns, check-in replies, approved deletion, category revisions, escalation reservations and synthetic export resume. The expanded smoke subset passed 92 tests plus deployment guards and backup checks. Existing deprecation warnings remain. Dashboard production build, audio frame ordering and cancellation tests, Playwright Home fixtures at 390 and 1440 px, Caddy adaptation and diff checks passed.

**Recovery** — A disposable copy from schema 2 passed two upgrades and isolated rollback and restored schema 3 checks. All 29 copied files verified. Retained original rows include 61 sessions, 514 turns and 39 memories. The rehearsal produced 61 thread mappings and 42 versioned summaries. A new encrypted quiesced checkpoint is required at release.

**Ranking** — 504 synthetic records, 100 trials per condition. Sparse hybrid cold p50/p95 7.15/9.45 ms and warm 0.69/0.87 ms with 14,708 KiB peak process RSS. Concurrent smoke test load gave 7.75/10.38 ms cold and 0.68/0.87 ms warm. Weekend and résumé associations missed relevant projects. Exact name recall added an irrelevant project. Automatic retrieval remains disabled. A real concurrent agent and voice benchmark is still outstanding.

**Deployment** — None. No push, live migration, service interruption, provider calls for generation or real export processing. Phase 2 stays live.

**Device** — Pending A01–A04 and Phase 2 carryover checks. Measure microphone capture, model access, provider response latency, estimates, background completion and actual recall on iPhone and laptop. The phase exit gate stays open.

**Phase 3 live staging · 2026-12-22 UTC.** Gateway and engine revision 11bdc59 run schema and protocol 3. The engine is released and readiness reports compatible and ready. Dashboard was rebuilt and Caddy reloaded. The unauthenticated Home route returned 401. A fresh quiesced encrypted checkpoint was verified by decryption and isolated migration and restore rehearsal. It is retained at ~/nova-backups/nova-phase3-precutover.tar.gpg with SHA-256 eca8aacc27446e2e9c3142a21928fd6937490aa8e01da0d33ea4ad7b10c66476. Previous gateway and engine image ID is sha256:65ba6a547a67133c203658a48048a51194ee3f558453581ab06c35bbd81f5564 and dashboard image ID is sha256:9892f5b06dfbacf82005ee065c787c367d23bc6184c25071e216152757627f16. Physical device and provider generation checks remain open. Automatic retrieval remains disabled.

**Phase 3 Home route fix · 2026-12-22 UTC.** Luke confirmed seamless voice continuity after closing and reopening within a few seconds. Text, Memory and Usage initially failed because Caddy's single-file bind mount still pointed to the previous Caddyfile after the checkout update. Recreated Caddy and verified that the mounted file matches the checkout. Live HTTPS checks for the three GET routes and the Text POST now reach the gateway and return its expected authentication response without a Home session. Signed-in device checks for all three remain open.

**Phase 3 signed-in iPhone acceptance · 2026-12-22 UTC.** Luke confirmed seamless switching in both directions between voice and text. NOVA captured speech during voice startup and recalled the just-spoken context after switching to text. Memory displayed recent reports and Usage showed a $1.28 voice estimate. Usage displayed GPT-6 Luna for delegation, text and memory, and GPT-6.2 Sol as the stronger route. This closes the signed-in Home route retest and confirms first-word capture in the reported startup trial. Repeated cold-start timing, seeded long-term recall, correction and deletion, completion replay, cross-device isolation, and quiet check-in and Focus regression checks remain open in the Phase 3 runbook. The model labels confirm what Usage displays. Actual stronger-model execution was not part of this trial.

**Explicit memory save follow-up · 2026-12-22 UTC.** Luke reported that the requested fish fact was missing. Read-only checks found no matching memory or profile entry and recent completed passes reported zero observations. Revision 22f2473 instructs voice, text and the background pass to prioritize explicit memory requests and requires a successful save before confirming. The focused voice and memory suite passed 26 tests. Gateway and engine were deployed together and report ready on schema 3. A signed-in retest of explicit saving remains open.

**Phase 3 live recall retest · 2026-12-22 UTC.** Luke reported that NOVA recalled the test fact in a new text chat after retrying. The live turn records show a successful note_observation call in voice and a successful search_memory call in the later text session. This confirms that explicit saving and retrieval ran through the live tools. The earlier aborted request did not appear in the gateway logs. The retry worked. Correction and deletion remain covered by automated checks, with the other physical acceptance scenarios still listed in the Phase 3 runbook.

## Phase 4 — General events and interactions

Phase 3 passed the core live recall and continuity checks above. Keep its remaining checks tracked. Phase 4 uses the existing events.db reminder queue, automation revisions, signals and Notify outbox. Keep the home zone for source deadlines. Do not seed active routines.

1. Test additive scheduler metadata and stable recurring occurrences with simulated travel, DST, restart and edits.
2. Exercise deterministic and due-only reasoning dispatch, signal replay, leases, cancellation, expiry, budgets and Focus races.
3. Verify authorized queue tools and Home inspection, authenticated check-ins, submission-linked follow-ups and post-session reconciliation.
4. Rehearse restore and upgrade on isolated copies, verify paired gateway and engine, Home and proxy routes, then test both modes on the phone. Keep the exit gate open through real Focus release and duplicate checks.

**Source · 2026-12-22 UTC.** [Phase 4 candidate and recovery](PHASE_4.md) extends the existing reminder scheduler, rule revisions, signal records and central outbox. Added inspect_schedule and change_schedule to the shared dispatcher, authenticated Home schedule inspection, per-occurrence overrides, manual travel zone, conditional triggers, bounded reasoning and device-bound invitation handling. Morning and evening flows remain disabled. No sample alerts were activated.

**Tests.** 171 assistant tests passed including 16 Phase 4 tests, 108 tests passed in the overlapping smoke suite, the dashboard production build succeeded and Ruff passed on the new Python modules and test file. Existing deprecation and Vite script warnings remain. Two matching reads of the three live database files and journals were copied privately, recovered and restored through SQLite. Integrity and foreign keys passed. Two additive schema passes left the existing rules, reminder rows, notification rows and cards unchanged. The temporary copies were discarded. This rehearsal does not replace the retained quiesced checkpoint required at rollout.

**Deployment.** Local only. Phase 3 remains live. A fresh retained deployment checkpoint, paired release, proxy verification, live restart and actual due-time model execution remain open.

**Device.** A06–A09 and real Focus, travel, cancellation and duplicate checks remain open. Stop at the Phase 4 gate.

**Phase 4 live rollout · 2026-12-22 UTC.** Deployed revision 64b78b0 from the local Phase 4 branch. Gateway and engine use the same image and reported compatible on protocol and schema 3 while held, then ready after release. The initial health probe hit a transient connection reset during gateway startup. The next probe passed and the rollout resumed from the held-engine step. Dashboard and Caddy were recreated. The mounted Caddyfile matches the checkout, the Home manifest loads over trusted TLS, and unauthenticated Home, Schedule, Threads, Memory, Usage, Jobs and notification settings requests returned 401. The live Schedule query succeeded and the engine log had no error or critical entries in the sampled minute.

**Recovery.** Retained the quiesced encrypted checkpoint at ~/nova-backups/nova-phase4-20261222T044248Z.tar.gpg with SHA-256 d50075f10b157684eeef5796792a728fa72815a581983c61eda8abc13d106592. It contains the NOVA state and previous mounted Caddyfile. Verified decryption, archive equality, four SQLite databases and two isolated additive upgrade passes before releasing the engine. Previous gateway, engine and dashboard images are retained under their pre-phase4 tags.

**Live acceptance pending.** Signed-in iPhone and laptop checks, an actual due-time model run, real Focus release and check-in completion, and restart testing with a pending occurrence remain open. The Phase 4 exit gate stays open.

**Phase 4 device acceptance.** Luke confirmed that the reminder functionality works and the reminder appears in NOVA Home's Schedule view. This closes the signed-in reminder visibility check. Due-time reasoning, check-in completion across voice and text, travel rescheduling, and persistence through an engine restart still need live evidence. The report did not separately describe Focus release or delivery count.

**Scheduled reasoning device test.** Luke canceled a direct notification and scheduled a replacement reasoning event with a one-minute follow-up. The engine claimed the replacement at its due time. The provider rejected JSON object mode because the input lacked an explicit JSON instruction. Changed the request to the strict schema mode used by the memory pass. The check-in and follow-up still need a fresh device trial.
