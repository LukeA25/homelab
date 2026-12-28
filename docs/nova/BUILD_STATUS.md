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

**Scheduled reasoning hotfix.** Revision 6aa1358 is live and the matched gateway and engine report ready. All 16 Phase 4 tests passed. The real provider returned a valid no-op through the fixed request in an isolated container with synthetic input. The original check-in exhausted three retries on the previous revision and has no delivery record. No replacement was queued during the fix.

**Home scrolling fix.** Dashboard revision 1a1d6c8 is live. Restored vertical scrolling within the portrait Home panel. Playwright reached the bottom tile at 360 by 640 pixels with overflowing content and the viewport-sized frame intact. The production build, 108 smoke tests, dashboard health and live stylesheet check passed. The previous dashboard image is tagged pre-home-scroll.

**Chat schedule error handling.** Live chat metadata showed successful schedule lookups alternating with rejected edits. The original reason was unavailable in the audit log. Revision 125e85d returns the scheduler's validation reason, reuses the rejection for identical calls within the turn, and ends the turn with tools disabled if it hits the limit. All 172 assistant tests passed and the paired release reported ready. Luke separately confirmed earlier notification tests worked but the Home web app was absent from the phone at the time.

**Relative schedule time fix.** The latest chat rejection came from an invalid absolute timestamp. A synthetic model call with the revised tool emitted the requested delay, expiry duration and follow-up interval along with blank absolute timestamps. The scheduler now computes elapsed times on the server and accepts that exact argument shape, while rejecting conflicting nonblank timestamps. All 173 assistant tests passed. Paired revision 75f9171 is live and ready. The rejected request created no replacement event.

**Eastern midnight retest.** Chat saved the new reasoning event for 05:25 UTC, equivalent to 12:25 a.m. Eastern. The ready engine had not attempted it at 05:30 UTC. The event had an explicit Focus-off trigger and was waiting for a new Focus-off report. Current Focus was already off. The time zone remained America/Chicago as the home fallback. No event edits were applied during diagnosis.

**Focus state fix.** The newer test expired without an attempt while waiting for a Focus-off transition, even though Focus was off. Revision a6ba79d uses the current fresh Focus state and retains the final delivery gate. All 176 assistant tests passed, including Focus already off, enabled and stale. The ready engine processed the older unexpired test in one attempt after deployment. Notify accepted one invite and recorded one scheduled follow-up. The newer expired test stayed expired. Phone display remains to be confirmed.

**iPhone delivery confirmed.** Luke reported receiving the notification after the Focus-state fix. This confirms the previously held reasoning event reached the phone with Focus already off. Opening the invite across text and voice and canceling the follow-up on completion still need live confirmation.

**Check-in completion and greeting.** Luke received the notifications and completed the invitation by asking NOVA to mark it complete. Live records show a linked thread, a completed invitation and two previously submitted follow-ups with none pending. This trial confirms completion but did not observe cancellation before a pending follow-up was sent. Luke reported that “what’s up?” did not explain the invitation. Revision f05b94d gives text and voice the same instructions to explain the opened invitation in response to a greeting. All 178 assistant tests passed, including both entry points. The paired release reports ready. Device verification of the new greeting remains open.

**Follow-up cancellation confirmed.** The manually queued test reached the phone. Luke opened the check-in and completed it before the five-minute reasoning follow-up. The live invitation is completed and the follow-up is cancelled with zero attempts and no delivery row.

**Automatic check-in opening.** Revision f7a77c4 is live. A newly opened text check-in adds the invite as its first message. Voice requests an opening after the user chooses to talk and the peer and data channel are connected, yielding if the user has started speaking. The existing conversation history suppresses the opening on a mode switch. All 178 assistant tests passed and the dashboard build succeeded. The matched pair is ready. The proxy rejects a credential-free same-origin opening request with 401 and a cross-origin request with 403. Spoken playback on the physical iPhone remains to be verified.

**Phase 8 requirement.** Close the text session during normal native app backgrounding while preserving its thread. Keep active voice connected through normal backgrounding, app switching and screen lock until End, subject to actual iOS audio and process lifecycle constraints. Verify on a physical iPhone.

**Travel zone device check.** Luke confirmed manually changing NOVA's current time zone by asking it in conversation. Automatic time-zone reporting is planned for Phase 9. It can use the phone's IANA time-zone report without requiring GPS coordinates. Live verification of editing one recurring occurrence remains open.

**Spoken opening verified on iPhone.** The Voice opening test was accepted for delivery. The linked live session recorded NOVA as the first speaker, and the invitation reached Completed.

**Automatic close after check-in completion.** Revision acfe97a is live. Confirmed completion of the active check-in ends text after showing the reply. Voice waits for confirmation playback to finish, with a 12-second fallback if playback completion is unreported. The conversation remains in history. All 178 assistant tests, 115 smoke tests and the dashboard production build passed. The paired gateway and engine report ready and the dashboard reports healthy. Device verification of automatic closing remains open.

**Direct completion retry.** The first automatic-close test opened in voice and NOVA spoke first. The invitation stayed active because chat interpreted the utterance as a plan edit. Revision 5b41348 is live and recognizes explicit completion phrases directly on the authorized open invitation in text and voice. The paired services report ready and 179 assistant tests passed. Notify accepted a fresh retry invite. Physical-device completion and close on this revision remain to be confirmed.

**Return to Home after completion.** The retry showed a completed invitation and a voice session ended as checkin_completed, but the phone stayed on the idle voice panel. Revision 96a729e routes a finished check-in voice session through the X transition. The browser checks the server's completed state as confirmation playback finishes. Text uses its existing close action after the confirmation. A simulated voice client verified that the opening leaves the panel open and the completed reply closes it and stops the mic. All 179 assistant tests and the dashboard build passed. Gateway and engine are ready, and the dashboard reports healthy. iPhone retest of the window transition remains open.

**Prompt confirmation close.** The phone test confirmed that the window returned to Home, but the user had to say goodbye while the 12-second fallback was running. The newest revision d8a116b distinguishes the spoken completion confirmation from a repeated command. When the playback-finished signal is absent, the gateway closes after a short grace period following the confirmation and tells the browser to return Home as shutdown starts. The gateway and engine report ready, the dashboard is healthy, and the production build, 180 assistant tests, 117 smoke tests and simulated browser check passed. The revised close timing awaits an iPhone retest.

**Phase 4 session close command**

- Source revision ed689a7 adds close_session for the current session only. Direct close requests and clear goodbyes also work without model delegation. Inferred endings require a strong user sign-off. Check-ins still require confirmed completion before reporting success. Voice uses playback completion with a timed fallback. Home dismisses idle sessions after two minutes for voice and ten minutes for text, retaining unsent drafts.
- Verification passed for 185 assistant tests, 122 smoke tests, the dashboard production build and simulated browser microphone release and close callbacks.
- Deployment verified with both APIs healthy, paired services ready and compatible, the scoped command registered and the new dashboard bundle present. Rollback images for assistant-assistant, nova-engine and dashboard-dashboard carry the pre-session-close tag. No schema changes.
- Device verification remains open for final playback and return to Home without a second goodbye.

**Phase 4 gate review.** Luke confirmed the deployed session-close behavior works on his device. Earlier live checks confirmed due-time reasoning, Focus-aware delivery, a spoken opening, manual travel time-zone changes and cancellation of a pending follow-up on completion. Phase 5 planning can begin. Before starting Phase 5 implementation, finish the live scheduler checks. Move a single occurrence of a test series and verify the next occurrence stays on its original schedule. Verify a pending occurrence survives an engine restart and produces one delivery. Record both results here before closing Phase 4.

## Phase 5 — Shared goals, activity, tasks and calendar

[Milestones, contracts, migration, acceptance and rollback](PHASE_5.md). Planning only. Phase 4 live recurrence and restart checks remain prerequisites for implementation.

- **Source and live baseline** — ed689a7 gateway and engine ready, schema and protocol 3. Read-only counts and decision rationale are in the plan.
- **P5-01 investigation** — Luke reports a merge error blocking workout logging. A simulated 409 with separate remote and pending starts reproduced the client lock in journal.js. The server held 26 events, one finished session and zero open sessions. Phone history and pending entries remain to be reconciled before activity import.
- **P5-02 through P5-05** — shared events.db storage, effective-dated goals, confirmed activity, Gym progress, personal tasks, linked reminders and Homework projection.
- **P5-06 through P5-09** — CalDAV sync and scoped edits, authorized wake adjustments, feasible planning, Home views and release acceptance. Record A10–A12, A15 and A24 against each tested revision.
- **Acceptance** — implementation, automated suites, migration rehearsal, deployment and device verification pending. Calendar selection and adoption of the four-visit Gym default remain open.

**Phase 4 gate closed for Phase 5 implementation.** On 2026-12-22 the live dispatcher moved the Dec 23 occurrence of disposable daily rule 11db72f688be4627 to Dec 22 at 13:36:54 Eastern. Dec 24 stayed at 09:00 Eastern. Retiring the rule cancelled the other 14 slots. The moved occurrence survived an engine restart, completed and had one submitted outbox record with one acceptance and zero failures. Luke confirmed one phone alert. This check used the dispatcher directly. Earlier voice and text checks are recorded above.

**P5-01 Gym repair.** Production had 26 rows with maximum revision 27 after a merge. An isolated regression reproduced 409 on the next save. The repair uses retained positions, batches offline recovery atomically, preserves a local recovery copy for rebases and removes startup merge configuration. Eleven Python tests, training and reconciliation tests, and the mobile Chromium workout/offline test passed. Gym alone was deployed with a verified backup at /data/backups/gym-20261222T183713Z-erjw_nwf.sqlite and image gym-app-gym-app:pre-phase5-sync. Health passed and an isolated copy of all 26 rows accepted one write and its retry. Awaiting phone reconciliation.

### Phase 5 progress · 2026-12-22

**Live and device evidence.** Luke confirmed the Gym repair worked on his iPhone. Verified the pre-removal backup /data/backups/gym-20261222T184231Z-bnis6_2b.sqlite. Removed only the requested empty start/finish pair with no sets. Preserved the earlier 26 events and nine sets. Saved and verified Luke’s explicit four-visits-per-week target in Gym. Read-only iCloud discovery resolved Spiritual, Personal, Work, School and BYX Brotherhood uniquely. Luke permits direct requested single creates and edits there. Series changes and cancellations require approval. No live calendar writes or test calendar selection.

**Local source.** P5-02–09 staged in part. Schema 4, authenticated planning, goals and pauses, corrections, task-linked reminders, Homework projection, Gym attendance import, conditional calendar changes, availability, wake links and Home views. See [release notes and remaining work](PHASE_5.md#staged-implementation-notes--december-22). The only Phase 5 production release so far is the Gym sync repair. No live schema upgrade, direct calendar grants, central Gym import or TV changes.

**Verification.** Private restore from the encrypted Phase 4 checkpoint verified 30 files and restored table counts, repeated upgrade, rollback and upgraded restore with planning_imports present. Gym passed 12 Python tests and JavaScript training, reconciliation and scope checks. Dashboard production build and Caddy validation passed. Simulated Home sessions at 375 and 1280 pixels created a goal and a task, completed the task and passed layout checks. These used mocked API data.

**Final local checks.** 200 assistant tests and 141 overlapping smoke tests passed with 18 deprecation warnings per run. A regression test exposed missing snapshots invalidating approved wake links. After correction, a missing instance preserves the authorization and a confirmed cancellation adjusts only the linked date. An ambiguous write test verifies replay is blocked after a lost response. Phase 5 remains open. Hold live calendar tests for Luke’s disposable calendar and complete the remaining release checks before Phase 6.

**Phase 5 live rollout · 2026-12-22 UTC.** Released local revision ce5aa14. The gateway and engine use the same image, report schema 4 and protocol 3, and are ready after releasing the engine hold. Rebuilt Gym and dashboard and reloaded validated Caddy routes. Imported the approved four-visit Gym target and reran the import successfully. A planning read with the primary device’s scopes returned one goal with target four and available Homework data. The engine refreshed six iCloud calendars. Home, planning, Gym progress and Schedule denied unsigned requests over TLS. The TV wake endpoint also rejected a request without a session.

**Recovery.** Retained ~/nova-backups/nova-phase5-20261222T190733Z.tar.gpg with SHA-256 bb9a53946c3abf80f28487da1ca39a526f9e2280a1eddc3449d254341074923c. It contains quiesced NOVA state, an integrity-checked Gym SQLite backup and the prior Caddyfile. Verified decryption and byte equality before rehearsing repeated upgrade, rollback and restored table counts in isolation. Previous images are retained under nova-recovery:pre-phase5-{gateway,engine,dashboard,gym}.

**Acceptance pending.** Test signed-in Home, goal history and pauses, task persistence and reminder cancellation, cross-mode planning, Homework projection, calendar reads and availability, and waking the TV with a dated override. Live calendar writes and direct-calendar grants remain pending disposable-calendar acceptance. Record the device observations before closing Phase 5.

**Phase 5 device follow-up.** Luke exercised the first four device tests and reported difficulty with tasks and repeated calendar approvals. The linked task reminder was cancelled 102 seconds before its due time with zero push attempts. A separate voice-created reminder sent one alert. Two calendar creations returned created with distinct titles and times after several pending approvals expired or were superseded. Local follow-up keeps identical pending calendar approvals stable, recognizes explicit confirmations such as “I approve,” blocks a repeat calendar write during the voice approval reply, and directs NOVA to use task-linked reminders. Signed-in retest pending after deployment.

**Direct calendar requests live.** Luke confirmed that explicit adds and individual edits should run without a separate approval. Released d4153a8 as a matched ready gateway and engine on schema 4. Verified unique grants for Spiritual, Personal, Work, School and BYX Brotherhood. Cancellations and series changes retain approval. The live search retrieved a strong version for an existing approved event. All 205 assistant tests passed before rollout. Retained ~/nova-backups/nova-before-direct-calendar-20261222T193515Z.tar.gpg and verified an isolated restore. Prior images are tagged nova-recovery:pre-direct-calendar-{gateway,engine}. No new iCloud test writes were made. Disposable-calendar acceptance remains open.

**Calendar categories live · 2026-12-22.** Gateway and engine 1a3954d ready on schema 4. All five event calendars share the same editing policy. The sixth iCloud collection supports VTODO only. NOVA uses explicit destinations, recent category memories and event clues. Ambiguous creates can resume from the same device and thread for three minutes. The assistant suite passed 206 tests. Verified both live prompts, Spiritual matches for Holy Hour and spiritual direction, and clarification for Meeting without creating events. Verified encrypted checkpoint ~/nova-backups/nova-before-categories-20261222T195639Z.tar.gpg and retained nova-recovery:pre-categories. Live disposable-calendar writes and device acceptance remain open.

### Phase 5 approvals and scheduling · 2026-12-23

**Source.** Schema 5, 30-minute calendar drafts, linked blocks, conflict handling, direct user-requested calendar changes and 30-day undo history. Natural confirmation and Home actions retain device scopes. See the December 23 policy update in PHASE_5.md.

**Tests.** Assistant suite 208 passed. Smoke suite 149 overlapping tests passed. Dashboard production build and simulated Home approval, decline and undo checks passed at phone and laptop widths. Caddy configuration validated. Calendar writes used an isolated provider fixture. Approval interpretation used mocked responses.

**Device.** Pending real phone and disposable-calendar acceptance. Phase 5 remains open.

**Deployment.** Released e27bff2 on protocol 3 and verified schema 5. Gateway and engine matched on hold and were ready after release. Home, gateway, engine and Caddy running with zero restart counts. Verified local TLS and unauthenticated 401 on interactions, actions, jobs and plan. Confirmed 300-second expiration and nine protected tools. Verified the primary device's three prompt paths, action listing, Meeting fallback and two Spiritual examples. A read-only conflict query succeeded across six iCloud collections with five selected calendars. No live provider test writes.

**Recovery.** Retained ~/nova-backups/nova-before-actions-20261223T052755Z.tar.gpg with SHA-256 52a4662e0ef6b4c6287c2b9c000cef805288de958c2f3bc0f33789a3751a4965. Verified decryption, 31 files, restored table counts, repeated migration, isolated rollback and upgraded restore before live migration. Previous images are nova-recovery:pre-actions-{gateway,engine,dashboard}. Previous Caddyfile is in de8e25e.

### Phase 5 opening agenda · 2026-12-23

**Device evidence before change.** User verified conflict detection and an externally moved call. The previous voice flow took 160 seconds and revealed commitments one at a time.

**Source and tests.** f93dbc9 shares a calendar.read-scoped agenda through tomorrow, capped at 16 upcoming events and using snapshots younger than 20 minutes. Assistant tests passed 209, including the evening prompt regression. Smoke tests passed 150 overlapping cases.

**Deployment.** Gateway and engine healthy and ready together on schema 5. Verified the primary device's voice, backend and text prompts contained all three local evening appointments including the externally moved call. Retained nova-recovery:pre-agenda-context and verified the previous encrypted checkpoint in isolation. No migration required.

**Device retest.** Spoken gap selection and end-to-end timing pending.

### Phase 5 acceptance review · 2026-12-24

**Additional live evidence.** The December 23 voice logs show successful scheduling with linked prep, moves and cancellation on schema 5, and a later voice session on f93dbc9 identified both evening commitments and saved two requested call moves. The weekly wake change was verified in saved state. Physical TV and light execution still needs observation.

**Gate remains open.** Live one-off calendar writes, conflict detection and external edits have evidence. The formal iCloud recurrence and linked wake scenario awaits a designated test calendar. Goal progress parity and deduplication, pause and target history, task and Homework workflows with delivery checks, and the distinction between planned and completed activity still need complete acceptance evidence. See PHASE_5.md for remaining implementation and validation.

**December 26 device report.** Luke confirmed that wake changes work and NOVA can read his Gym progress. The report covers those user-visible behaviors. Calendar-triggered wake adjustments on a recurring test event, Gym deduplication and pause history, and the full personal-task and Homework workflow still need acceptance evidence.

### Phase 5 text task fix · 2026-12-26

**Device evidence before fix.** The text session successfully read Homework and found a free slot. Both task requests failed after four attempts each, and no matching task was saved. The text provider could require optional tool arguments, while creating a task requires omitting its ID.

**Source and tests.** Revision 516eb07 explicitly preserves optional arguments in both voice and text tool declarations. Gateway argument validation remains in effect. All 210 assistant tests and 151 overlapping smoke tests passed.

**Deployment.** Gateway and engine ready on 516eb07 and schema 5. Verified the live task tool declaration. The prior image is tagged nova-recovery:pre-optional-tool-args. The retained Phase 5 checkpoint passed the isolated restore rehearsal. No migration was needed.

**Device retest.** Text task creation and the subsequent reminder workflow are pending.

**Task retest on 516eb07.** Luke confirmed creation, rescheduling and completion worked. Live task history shows one 15-minute task created for December 26, moved to December 27, and marked done at revision 3. No linked reminder or separate reminder matching the test name existed, so this retest establishes task persistence and edits. An earlier linked reminder cancellation with zero push attempts is recorded above.

**Additional device acceptance.** Luke confirmed that recurrence and moving an event worked in his earlier test. He also asked NOVA to add a workout he had already done and confirmed it did not create a duplicate. This records the user-visible results of those scenarios. The calendar-triggered wake link, goal pause and target history, and Homework with an open assignment remain separate checks.

**Acceptance scope update.** Luke confirmed a one-time wake change for tomorrow worked. Record the dated wake override as passed. At Luke's direction, defer the additional Gym goal-history and Homework-with-an-open-assignment checks. Earlier device evidence covers Gym progress visibility and deduplication, and Homework correctly returned no open assignments during the test. The automatic link from a calendar cancellation to a dated wake change remains unverified on device. The manual override and recurrence checks do not exercise that link together.

**Phase 5 device sign-off.** Luke deferred live testing of automatic wake adjustments triggered by calendar cancellations. Manual dated wake changes passed. The agreed device checklist is complete with the calendar-linked wake, additional Gym history, and open-assignment Homework checks deferred. The linked wake behavior has automated coverage and remains unverified on device. Preserve the deferred checks for future use of those workflows.

## Phase 6 · Planning only · 2026-12-26

Luke accepted Phase 5 with the three recorded device deferrals. [Detailed Phase 6 plan](PHASE_6.md) awaits review. Baseline 516eb07, schema 5 and protocol 3 per the last paired deployment. The initial GPT-Live API review supports a client delegation experiment. Real account, sideband and phone behavior require the 6.1a probe.

| Milestone | Dependency | Acceptance evidence to collect |
|---|---|---|
| 6.1 Async voice and execution | Phases 3–5 | A01, A02, A24, paired latency and cost, overlapping voice and jobs, delivery, correction, cancellation, approvals and recovery |
| 6.2 Evidence and simulation | 6.1 | Scoped planning inputs, A10–12 regressions, synthetic clock, memory and location fixtures |
| 6.3 Personalized passes | 6.2 | A06, A08, A13–15, A24, live-authorized dry runs, Focus, follow-up and autonomy |
| 6.4 Artifacts and revisions | 6.1–2 | A16, shared renderer, progress, revision and cross-mode tests |
| 6.5 Custom rendering | 6.4 | A16, isolation, responsiveness and Luke’s visual review |
| 6.6 Release and exit | All above | Recovery rehearsal, readiness, measured phone acceptance and Phase 7 decision |

**Source** — planning documents only. **Tests** — pending implementation. **Deployment** — pending. **Device acceptance** — pending. Stop for plan review before implementation.

## Phase 6.1 · Asynchronous voice candidate

2026-12-26 · Luke authorized implementation and testing of 6.1. Base 516eb07. [Design and rollout controls](PHASE_6.md). Milestone remains open.

**Source** — Added client delegation, transcript intake, durable job leases and fenced steps, scoped direct routing and bounded Luna execution, independent approval and draft handling, same-thread delivery, memory deferral, cancellation and replacement in Home and tools. Added schema 6, recovery checks, timing marks and offline benchmark. Existing persona remains editable through the gateway.

**Automated evidence** — 228 assistant tests and 169 smoke tests passed, with overlapping coverage and 18 deprecation warnings per run. Dashboard production build and Caddy validation passed. Chromium fixtures at 375 and 1280 px passed job details, replace, cancel, approval, decline, undo, goal, task and layout checks. Tests covered replay, trailing negation, read recovery, uncertain submitted writes, amendment races, scope loss, multiple proposals, approval arrival during interpretation, check-in opening and closing in both modes and memory after disconnect. Retained pre-actions encrypted archive restored in a network-isolated container. Verified 31 files and restored table counts, two upgrades, rollback and upgraded restore. Separate schema 5 fixture retained a pending calendar draft across an interrupted upgrade and retry.

**Provider evidence** — Real GPT-Live-1.2 WebRTC with synthesized audio and isolated adapters. During a delayed lookup, client mode answered an unrelated arithmetic question and spoke the lookup result on arrival. In a matched gateway comparison a 12 s bedroom read was followed by a living-room light command. From last meaningful input delta to simulated write, Responses took 7.10 s and client delegation took 0.47 s. The client trial spoke the second result first and started the first result 1.12 s after the read finished. A repeat client run produced both automatic results and one simulated write at 0.62 s after the final word. No live device writes. An earlier fast synthetic utterance lost its opening words and one fixture reported the wrong room. Those runs do not establish first-word reliability. These are sideband transcript timings and adapter observations, not measured iPhone playback or production savings.

**Local timing** — scripts/nova-voice-bench.py, 20 network-isolated commands with final input and delegation together. Median/p95 milliseconds were 354/377 to queue creation, 403/432 to simulated dispatch and 466/494 from completion to local submission. The 320 ms trailing-word guard exceeds the 250 ms proposed acceptance target for simultaneous input. Keep the guard until earlier durable intake can reject incomplete commands safely. The local result path narrowly met 500 ms in this sample.

**Deployment** — No production migration, release, push or device enablement. Default remains Responses. The next release requires a current checkpoint and paired gateway and engine rollout with Home and Caddy.

**Device and remaining gates** — Pending A01/A02/A24 on the selected iPhone, matched cold and warm phone trials with costs, barge-in, first-word capture, correction and cancellation during actual speech, overlapping approval and reconnect twice with text handoff. Verify provider timeout, engine outage and domain-specific reconciliation before broad rollout. Work within one instruction is ordered, but cross-job dependency resolution and automatic recovery of ambiguous writes remain limited. Visual generation belongs to 6.4. No 6.2 work started.

### 6.1 primary phone rollout · 2026-12-27

**Deployment** — Deployed 6d67df1 to the gateway and engine, plus Home and the Caddy routes. Readiness confirmed schema 6, protocol 3 and matching revisions after releasing the hold. HTTPS Home and both job routes returned 401 without a session. The primary push device is active and has both voice and memory scopes. This release set `NOVA_CLIENT_DELEGATION=primary` on the gateway container. Reapply it on a manual recreate while the phone trial is active. An empty value returns new sessions to Responses mode.

**Recovery** — Retained `~/nova-backups/nova-before61-20261227T000348Z.tar.gpg`. SHA-256 `33342d8ae8df5fdd43f4a9f6a4afde01fafb11dc1a848ca28b382baaf6587e3e`. The isolated rehearsal verified 32 files, all restored table counts, two upgrades, rollback and restoration of the upgraded copy. Previous images are tagged `nova-recovery:pre61-gateway`, `nova-recovery:pre61-engine` and `nova-recovery:pre61-dashboard`.

**Device acceptance** — Pending Luke’s tests on the selected iPhone. Keep 6.1 open and 6.2 on hold until review.

### 6.1 iPhone feedback · 2026-12-28

**Device** — The light command worked. The user noticed extra voice delay. Homework's creation request returned 400, and a read-only check confirmed the test assignment was absent. The catalog has MATH 2810. The service requires a full course code, while the user supplied 2810. The tool receipt retained the generic outcome and cannot establish the exact rejected field. The gateway misclassified the 400 as unknown, and NOVA tried a coding worker status lookup during the follow-up.

**Timing** — The lights-off request took about 1.3 s from queue creation to the recorded tool result, then 1.6 s to provider injection acknowledgment. The transcript was saved another 1.4 s later. Transcript save time does not measure the start of audible speech. This test did not include a matched Responses baseline or overlapping operations.

**Source and tests** — Local fix resolves unique course numbers using the Homework catalog, preserves ambiguity and validation feedback, and routes polite explicit light commands without Luna. The contextual “turn it off” still uses Luna. 31 focused adapter, registry and voice tests passed. Production remains on 6d67df1.

### 6.1.1 conversational inference · 2026-12-28

**Source** — 4ea235f adds scoped recent app references for voice and text, interpretation of missing details and corrections, course and calendar search, relative lighting, Gym set reuse, partial manual Finance edits, conversational controls and preference learning in the existing memory pass. Defaults include bedroom for “my lights” and 30 minutes for routine timed calls and meetings when duration is missing. See [Phase 6](PHASE_6.md).

**Tests** — 239 assistant tests, 173 overlapping smoke tests and one isolated Finance contract test passed. A synthetic Luna interaction used “math class” with a mocked Homework write and resolved “remind me about it in ten” to the same assignment and a ten-minute delay. An initial fixture omitted schedule inspection and was corrected before repeating the test.

**Deployment** — Finance and the paired assistant and engine were released. Protocol 3, schema 6 and revision 4ea235f matched with the engine held and after release. Verified primary phone routing, direct “my lights” routing, live resolution of “my math class” to MATH 2810 and a Finance read. The verified online checkpoint is ~/nova-backups/before-inference-20261228T022226Z.tar.gpg with SHA-256 11eaaa7f2196fd6f750f6cc7768f45abad41034d8be3d85edb486a3d05530552. Recovery images use nova-recovery:pre-inference-gateway, pre-inference-engine and pre-inference-finance. Restore the gateway and engine together before reverting Finance. Reapply NOVA_CLIENT_DELEGATION=primary on gateway recreation during this trial.

**Device** — Awaiting iPhone verification, including contextual corrections, first-word capture, latency and overlapping work. Phase 6.1 remains open.

### 6.1 latency follow-up · 2026-12-28

Luke reported that conversational inference improved and signed off on that aspect. He still noticed a voice delay. In the latest phone session, the gateway claimed jobs 20–40 ms after creating them. The reminder took 2.85 s from queue creation through backend completion, followed by 0.28 s to result submission and 0.83 s to provider injection acknowledgment. The Homework creation and correction took 4.44 s and 2.38 s through backend completion. The phone recording has no playback timing.

Compared both modes on release 4ea235f using the same synthetic speech per request over WebRTC. The lights used a simulated adapter. The reminder used a disposable database and the real scheduler. Measured seconds from last meaningful user transcript delta. One valid pair per scenario. An initial reminder fixture returned a fixed date unrelated to the request and was excluded.

| Request | Responses action | Client action | Responses first words | Client first words | Responses confirmation | Client confirmation |
|---|---:|---:|---:|---:|---:|---:|
| Bedroom lights on | 0.41 | 0.40 | 0.16 | 1.77 | 1.98 | 1.77 |
| Reminder tomorrow morning | 1.48 | 2.52 | 0.70 | 4.46 | 3.09 | 4.46 |

The older mode spoke an acknowledgment during execution. The new mode waited for the result in both trials. The earlier overlap test remains distinct. A second light action took 0.47 s in client mode and 7.10 s in Responses while a 12 s lookup ran. These samples support a latency tradeoff and cannot establish a phone percentile. No runtime changes in this investigation. Phase 6.1 remains open for latency review.

### 6.1 voice acknowledgments · 2026-12-28

**Source** — Revision `5382f4e` allows the provider's native acknowledgment while delegation runs. Guidance calls for one short, varied acknowledgment when work is still pending and a direct result when ready.

**Tests** — Isolated WebRTC samples put reminder first audio at about 2.57 s with native acknowledgments versus 5.59 s with suppression. Simulated lights first audio was about 2.9 s in both modes. The smoke suite passed 173 tests plus the backup rehearsal and deploy guard.

**Deployment** — Paired gateway and engine ready on revision `5382f4e`, protocol 3 and schema 6. Gateway health passed, primary phone routing remained active and the local Caddy route returned 401 without credentials. Host DNS did not resolve the Home name during the check, so the proxy check used a local address with the Home hostname. The encrypted checkpoint `~/nova-backups/before-voice-acks-20261228T053408Z.tar.gpg` passed restore and archive comparison. SHA-256 `d0b815056b7eedee8ab6ec15a6834420d7992029ec6f15f3ccf3d7042d2d1b72`. The original image ID could no longer be tagged after rebuilding. Recovery tags `nova-recovery:pre-voice-acks-gateway` and `nova-recovery:pre-voice-acks-engine` were built from the previous source revision `4ea235f`.

**Device** — Luke accepted the acknowledgment update on iPhone. Timing felt good and the behavior worked. Some acknowledgments felt cut short or forced. Future tuning can let the phrasing fit the conversation without a fixed one-word or one-line limit. The acknowledgment item is closed with the deployed behavior.

**Future consideration** — After the current NOVA V2 plan, Luke may evaluate a voice pipeline with separate speech recognition, language model and text-to-speech components.

### 6.1 partial results · 2026-12-28

**Finding** — Code review showed that a voice request with several steps reported only the later failure after an earlier step had succeeded. The new tests reproduced it on `49733f3`.

**Source** — Revision `a99dbaa` leads with confirmed steps whenever a request stops early. It covers rejected steps, open questions, partial calendar writes, provider failures and expired leases. An expired lease can name only the tool, since stored steps omit arguments. No schema change.

**Tests** — 246 assistant tests, the deploy guard and the backup rehearsal passed. Six of the seven new tests fail on the previous source. The seventh is a control. Replies from the model were scripted. No live provider trial.

**Deployment** — Paired gateway and engine ready on `a99dbaa`, protocol 3 and schema 6, released in 19 s with no open sessions or active jobs. `NOVA_CLIENT_DELEGATION=primary` now lives in `compose/assistant/.env`, so recreating the gateway keeps the trial mode. Encrypted checkpoint `~/nova-backups/before-partial-results-20261228T061110Z.tar.gpg` passed decryption, checksums and integrity checks. SHA-256 `a69d491cb7d3d4c25ea96cd4a4b9d40697cbebd26427367dd278681ab5e2e83e`. Previous images are `nova-recovery:pre-partial-results-gateway` and `nova-recovery:pre-partial-results-engine`.

**Device** — Pending. Ask for two actions where the second cannot succeed and check that NOVA reports both. The remaining 6.1d phone and failure checks stay open.

### 6.1 phone session and natural confirmation · 2026-12-28

**Device** — On `a99dbaa` Luke reported that most checks worked. The logs show first words captured, an unrelated question answered during a calendar lookup, and a reminder created, corrected and canceled. The correction needed a repeat. Removing one test assignment took three confirmations. The logs do not show a two-part request that stops partway, a topic change during a pending approval, or a reconnect. Those checks stay open.

**Cause** — The approval check treated a plain "Yeah" as unrelated when NOVA had paraphrased its question. Replaying it gave the wrong answer in 5 of 5 calls. Deletions also asked even when the request itself was clear. A correction that arrived after its request had run failed instead of editing the result.

**Source** — Revision `83129b7`. Replies are judged with the turns before them and any natural yes counts. Homework and guitar deletions use `ask: unclear`, so the gateway runs them when the user's own words clearly request the named item. The approval record is kept with `resolved_via` set to `request`. If the check fails or the item cannot be named, NOVA asks. Finance, memory, coding and protected operations still ask once. Late corrections use the app's edit tool. Course names match across plurals.

**Tests** — 255 assistant tests, the deploy guard and the backup rehearsal passed. Isolated real-model runs with synthetic data matched the expected decision in 155 of 155 calls, covering agreement, retraction, questions, conditions, wrong items and topic changes. In 18 replayed requests with stubbed tools, all 12 deletions ran without a question and the other 6 deleted nothing. Those replays took about 4 to 5 s each, up to 9 s.

**Deployment** — Paired release ready in 19 s on protocol 3 and schema 6. Encrypted checkpoint `~/nova-backups/before-natural-confirm-20261228T062549Z.tar.gpg` passed decryption, checksums and integrity checks. SHA-256 `7e4bedb36963751039b4bb890f7bc4a10b7deb01dc42e509bad0fd2fa20dce16`. Previous images are `nova-recovery:pre-natural-confirm-gateway` and `nova-recovery:pre-natural-confirm-engine`.

**Device retest** — Pending for one-step deletion, a casual yes, and a late correction.

### 6.1 forgetting memories · 2026-12-28

**Device** — On `83129b7` Luke reported that the first tests seemed good. The logs show an assignment removed after "never mind" without a question, and a two-part request that reported the lights done and the set not logged. Forgetting two test facts took two confirmations. One saved memory was erased when the call ended. The other fact was held in the profile and was never handled. NOVA described the scheduled removal as unconfirmed. The late reminder correction, a topic change during a pending approval and reconnects do not appear in the logs and stay open.

**Source** — Revision `b71b6c0`. `forget_memory` now uses `ask: unclear`. NOVA handles each fact named in a request, including profile lines, and says removal is set for the end of the conversation. The consent check sees the memory text, and the stored approval keeps only its ID.

**Tests** — 259 assistant tests passed. In 12 isolated real-model requests to forget facts, all named facts were handled without a question. Three questions about forgetting and three corrections deleted nothing.

**Deployment** — Paired release ready in 19 s on protocol 3 and schema 6. Encrypted checkpoint `~/nova-backups/before-forget-fix-20261228T063755Z.tar.gpg` passed decryption, checksums and integrity checks. SHA-256 `482c92292790ad63cc7787bf4ee9700967d7d0c2b21d21aa8e0dd4007b3a4673`. Previous images are `nova-recovery:pre-forget-fix-gateway` and `nova-recovery:pre-forget-fix-engine`.

**Known gap** — Erasure removes a saved fact and its exact evidence. Paraphrases in old transcripts and summaries stay searchable.

**Device retest** — Pending for forgetting the remaining profile fact.

### 6.1 forgetting and recaps · 2026-12-28

**Decision** — Luke limited forgetting to saved long-term memory. Past and current transcripts stay unchanged. The recap says that something was forgotten and never what. This closes the known gap recorded above as intended behavior.

**Source** — Revision `5ebf207`. `facts.forget` no longer edits turns. Recaps of conversations that supplied the fact, or that quote it, become a neutral note. The memory pass describes a forget request without its subject and saves no observation about it. The Home delete prompt matches.

**Tests** — 260 assistant tests passed. In 24 isolated real-model recaps with synthetic transcripts, 18 mentioned a forget request without naming the fact and 6 controls described ordinary deletions normally.

**Deployment** — Gateway, engine and dashboard released in 21 s on protocol 3 and schema 6. Encrypted checkpoint `~/nova-backups/before-recap-privacy-20261228T064540Z.tar.gpg` passed decryption, checksums and integrity checks. SHA-256 `68d2a67c95ed25a040992b095f0087e0fc51483584092016de6679fe903337ab`. Previous images are `nova-recovery:pre-recap-privacy-gateway`, `pre-recap-privacy-engine` and `pre-recap-privacy-dashboard`.

**Open** — The earlier forget on `83129b7` replaced words in one December 22 user turn and cleared that recap. The original remains in `before-natural-confirm-20261228T062549Z.tar.gpg`. Restoring it awaits Luke's decision. Device retest is pending.

### 6.1 acceptance · 2026-12-28

**Device** — Forgetting a profile fact ran without a question, the recap did not name it and the transcript was unchanged. Luke accepted 6.1 and waived the remaining checks. Those are the late reminder correction, two reconnects, a topic change during an approval, the provider timeout, the engine outage and the matched latency comparison. They have no device evidence. The December 22 message stays as edited.

### 6.2–6.5 check-ins and visuals · 2026-12-28

**Source** — `7cd478e` adds schema 7, planning evidence, check-in passes, visuals, the Home sheet and check-in controls. `cb5c60e` gives the model the exact reviewed part names and retries a silent provider stream after 40 seconds. See [as built](PHASE_6.md#as-built).

**Tests** — 336 assistant tests passed on `cb5c60e`. The deploy guard, backup checks and Caddy validation passed on `7cd478e`. In Chromium and WebKit, 32 isolation and rendering checks and 16 Home checks passed in each. These covered network, storage and page access attempts, endless loops, forged messages and hostile markup.

**Real model** — Check-in decisions were acceptable in 45 of 45 samples across 15 synthetic scenarios, median 2.4 s. An earlier run scored 42 of 45 and exposed an unreachable-goal rule that was fixed. Five sample visuals drew in 4 to 31 s and four edits took 1 to 3 s with only the requested change. Four further architecture drawings succeeded on the first attempt in 14 to 24 s.

**Deployment** — Two upgrades, rollback and restore passed on a private copy of live data. Gateway, engine, dashboard and Caddy routes released in 27 s with schema 7, then the gateway and engine in 22 s. Encrypted offline checkpoint `~/nova-backups/before-visuals-20261228T072039Z.tar.gpg` passed decryption, checksums and integrity checks. SHA-256 `6dffe433d845a4a7b491b830be8dbb9320c66b0ddd11ea4a303e8138cd1c4fdd`. Previous images are `nova-recovery:pre-visuals-gateway`, `pre-visuals-engine` and `pre-visuals-dashboard`. They need the schema 6 checkpoint.

**Live check** — The first live drawing failed after 119 s when the model used an unknown part name and the retry stalled. After `cb5c60e` the same request drew in 14 s. A practice morning check-in returned quiet in 2.7 s. No notification was sent.

**Open** — All four check-ins are in preview. Device acceptance is pending for voice-requested visuals, spoken edits, the interactive isolation proof on the iPhone and check-in quality. Stop for review before Phase 7.

### Visual judgment · 2026-12-28

**Source** — `8d6eeb3`. NOVA draws on its own when a picture adds to an explanation, can draw a described architecture change, and keeps the spoken explanation when a visual cannot start.

**Tests** — 340 assistant tests and the deploy guard passed. In two runs of `scripts/nova-visual-judgment.py`, all 28 real-model samples across 14 requests matched the expected choice each time. Three architecture-change drawings succeeded in 6 to 13 s.

**Deployment** — Gateway and engine released in 22 s on protocol 3 and schema 7. Database integrity passed with no restarts or log errors. Previous images are `nova-recovery:pre-judgment-gateway` and `pre-judgment-engine`. They work with the current data.

**Open** — The checks cover the backend's choice. Whether the speech model hands explanations over needs the phone.

### Live visuals · 2026-12-28

**Device** — Luke's session showed that a visual closed during voice could not be reopened, NOVA could not open saved visuals and drawings arrived in one piece after 4 to 21 s.

**Source** — `9a457ba`. Visuals and edits build on screen part by part, voice has a Visuals button, `show_visual` opens any saved visual, and NOVA extends the open visual as an explanation continues. Architecture drawings drop links that are not in the reviewed map. An unreleased build drew some arrows backwards. Links now name both ends.

**Tests** — 346 assistant tests and the deploy guard passed. Chromium and WebKit each passed 45 rendering, isolation and motion checks and 23 Home checks.

**Real model** — 51 of 51 choices matched, including edits to the open visual, reopening one from an earlier conversation and leaving it alone for small talk. First parts appeared in about 2 to 3 s for small drawings and 4 to 6 s for architecture. In 12 drawings the arrows pointed the right way.

**Deployment** — Gateway, engine and dashboard released in 24 s on protocol 3 and schema 7. Previous images are `nova-recovery:pre-live-visuals-gateway`, `pre-live-visuals-engine` and `pre-live-visuals-dashboard`. They work with the current data.

**Open** — Smoothness on the iPhone and spoken follow-ups need device acceptance.

### Diagram layout and movement · 2026-12-28

**Device** — Luke confirmed live visuals were much better. He asked for full 2D movement and reported lowercase names, cramped labels and arrows over boxes.

**Source** — `f659e14`. Rendering his saved diagrams traced the overlaps to the renderer and the lowercase text to missing drawing rules. Links now route in lanes around parts, and gaps grow to fit labels. Diagrams drag, pinch and zoom.

**Tests** — 346 assistant tests passed. In 356 checked layouts no link crossed a part or ran along an unrelated link. Links can still cross each other. All 26 real diagrams were clean. In random diagrams a line crossed a label in 7 of 250 typical and 19 of 80 crowded ones. Chromium and WebKit each passed 55 rendering, isolation, motion and movement checks and 23 Home checks.

**Real model** — Ten fresh drawings had no unneeded two-way arrows, and arrow direction was right in all six with a known answer.

**Deployment** — Gateway, engine and dashboard released as a pair on protocol 3 and schema 7. Previous images are `nova-recovery:pre-diagram-layout-gateway`, `pre-diagram-layout-engine` and `pre-diagram-layout-dashboard`. The temporary `nova-visual-lab` tuning page was removed after Luke accepted the default look.

**Open** — Touch movement on the iPhone.

### Phase 6 accepted provisionally · 2026-12-28

Luke marked Phase 6 complete for now, because the rest can only be judged through daily use. He turned all four check-ins on. Not yet confirmed on the device: diagram touch movement, the interactive isolation proof, spoken edits, delivery of a real check-in and check-in quality. The Pi-hole reboot test is also open. Reopen the phase if daily use shows a problem.

Next is the first part of [Phase 7](PHASE_7.md), then the iPhone app and UI work, then the rest of Phase 7.
