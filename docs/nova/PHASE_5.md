# Phase 5 implementation plan

Planning only. Phase 5 depends on Phases 2 and 4. Follow [the specification](../../NOVA_V2_ARCHITECTURE_AND_IMPLEMENTATION.md) §§5.1–5.5, Phase 5 and Appendix A. Track acceptance in [BUILD_STATUS.md](BUILD_STATUS.md). The first release should restore reliable workout logging before importing activity.

## Baseline and entry conditions

- Local source and paired live gateway and engine were at ed689a7, ready on protocol 3 and schema 3. Read-only counts were 40 personal reminder rows, 1 automation rule and 42 notification rows across all states. Gym returned 26 journal events, one finished session, zero open sessions and zero goal edits. Recount under a write hold for migration. The last Phase 4 run passed 185 assistant tests and 122 overlapping smoke tests.
- Before implementation, close the Phase 4 gate. Use one disposable recurrence, move one occurrence from the other conversation mode, inspect its successor, restart the engine while the moved event is pending and check one claim, one submission and one phone alert. Clean up the series and log IDs and times. Recheck Phase 2 Gym sync, Homework estimates, calendar access, device scopes and Home routing before depending on each.
- Keep Phase 6 morning, evening and weekly generation disabled. Use explicit travel estimates and manual zones until Phase 9. Preserve WebRTC, session closing, memory ownership, Focus, device-bound approvals and the worker.

## Decisions and tradeoffs

- Luke selected events.db for planning. Task completion, reminder cancellation and local outbox changes can commit together. A separate store would isolate reports but require crash reconciliation. Index source keys, dates, active statuses and links. Bound reads, keep network calls outside transactions and measure scheduler delays during chart queries.
- Luke wants partially paused weeks excused. Show the original target, actual count and an excused label. Exclude them from pass/fail and streak penalties. Use Monday weeks like Gym, record the period zone and preserve historical boundaries. Default target edits to the next period with an explicit effective date. The Gym default is four visits. Luke confirmed adoption on December 22. The live Gym journal holds the explicit four-visit target.
- Luke permits direct requested creates, edits and cancellations including series on selected calendars. Default unclear destinations to Personal. Ask before accepting conflicts. Select calendars by stable provider identity with an initially empty allowlist. Choose a disposable writable calendar before live tests. Selecting a calendar grants no autonomous planning authority.
- Luke permits automatic wake adjustments only for explicitly linked and authorized routines. Store the source, permitted change, bounds, zone, expiry and revocation. A cancellation alone supplies no new wake time. Ask if the authorization lacks an offset or exact time.
- Proposed Gym integration uses incremental reads through the existing protected adapter. This avoids making mobile sync depend on NOVA availability at the cost of a small import delay. Show last sync and refresh on demand. Proposed calendar sync uses bounded polling with a persisted cursor and periodic full reconciliation. Prefer a provider sync token where verified. Polling adds latency, so refresh before a consequential change.

## Milestones and independent acceptance

Paths below are relative to apps/assistant/app unless otherwise indicated. Each milestone runs against isolated fixtures before its live switch. Proposed routes and modules are implementation targets.

### P5-01 · Recover Gym logging first

In apps/gym-app/static/journal.js, sync compares pending and remote events after HTTP 409. Two starts trigger conflict even for distinct sessions. append then refuses new entries. Running the actual sync function in Node against a simulated stale revision, remote start/finish and separate local start reproduced the lock and retained the pending entry. The phone's local queue still needs inspection. The server's single active workout constraint in server.py is intentional.

1. Preserve a private export of the phone journal, including pending entries and drafts, and a verified server backup using backup.py. Check the actual origin and installed app. Avoid clearing storage or sharing journal contents in logs.
2. Compare acknowledged prefixes and stable event IDs with payload equality. Acknowledge exact replays once. Rebase independent sessions only when histories agree, boundaries are compatible and replay passes server validation. Recheck revision inside one server transaction for a multi-event import. Persist the merged client state only after acknowledgement, retaining a recovery copy across storage or network failures.
3. For divergent IDs, competing active sessions, overlapping edits or incompatible settings, show a review and export path with explicit choices. Preserve both histories until resolved. Keep server validation for pause, resume, finish, correction and undo. Allow retry after a new fetch. Preserve offline recording and the single-tab writer lock.
4. Extend test_journal.py and test_phone.cjs for the reproduced conflict, concurrent posts, stale prefix, partial upload, delayed acknowledgement, offline reload and actual ambiguity. Verify phone and laptop agree on IDs and counts after sync and a subsequent workout saves. Block import until reconciliation. Roll back the Gym build with both copies retained and reconcile any newly accepted IDs before retry.

### P5-02 · Storage, permissions and API foundation

Add schema4.py, extend migrations.py, v2.py, contracts/, engine.py and the backup/rehearsal checks. Keep the three existing databases. Advance the release marker through an explicit v3 → upgrading → v4 path, including fresh install and older upgrade paths. Preserve prior checksums. Verify paired readiness and schema compatibility before writes.

| Proposed events.db records | Required invariants |
| --- | --- |
| goals, goal_versions, goal_pauses | Stable identity, source mapping, effective intervals, unit and target validation, no overlapping versions |
| activities, activity_sources, activity_goals, corrections | Unique source and event key, revision, original evidence, confidence and supersession, unique activity per goal |
| tasks, reminder_links | Separate planned date and deadline, estimates, completion time, linked Phase 4 occurrence and source revision |
| commitments, calendar_sync, calendar_operations | Account, calendar, UID and original recurrence ID, ETag, tombstone, revision, operation receipt and reconciliation state |
| wake_rules, wake_overrides, planning_receipts | Bounded authorization and dated overrides, unique operation per principal and request, auditable result |

Use a private authenticated gateway router under /api/v2. All mutations require a stable request key and expected revision for existing records. Return ID, revision, effective state and links. Replaying the same request returns its receipt. Reject changed payloads for the same key and stale edits with 409. Return 422 for invalid input and explicit stale/unavailable status for upstream failures. Validate device, origin, scope and ownership on every request. Use bounded cursor pagination and date windows. Return only data allowed by each contributing scope.

Add narrow planning.read and planning.write grants, retain app.home for Home and existing gym, homework, calendar, home and nova.automations checks for linked actions. Review enrolled grants and wildcard access before release. Restrict Gym-only clients to their own progress. Keep approvals bound to the originating device and exact operation. Use dispatch.py, capabilities.yaml and tools.py together for UI and model mutations. Separate policy classes into distinct capabilities. Destructive changes and new standing authority require approval. Prevent task text, model output or calendar descriptions from granting authority. Redact private content from errors and audits. Limit compose/caddy/Caddyfile to specific routes and verbs.

Test fresh, upgrade, interrupted upgrade, second apply, integrity, foreign keys, denied scope, revoked device, duplicate requests, concurrent revisions and reader load during due reminders. Use tests/test_migrations.py, test_v2.py, test_registry.py, test_dispatch.py and new Phase 5 fixtures. Keep all features gated until their checks pass.

### P5-03 · Goals, habits and activity

Build goals.py and activities.py with GET/POST /goals and /activities, GET/PATCH by ID, explicit archive, pause/resume and correction operations, plus GET /progress and /timeline. Register scoped read and edit tools in both modes. Support boolean, frequency, duration, quantity and milestone scoring, optional aspirations, linked activities, priorities and preferences. Preserve original local date, zone, UTC interval and provenance. Keep confirmed and tentative totals distinct. Missing evidence stays unknown. Correct history by superseding an entry and recomputing affected periods.

Test all metrics, arbitrary units, DST and midnight, partial pauses, future changes, overlapping activities, multiple goals per activity and retrospective corrections. Verify daily and weekly totals and historical charts against fixed fixtures. Disable mutations independently if scoring differs and retain the evidence.

### P5-04 · One progress count across Gym, Home and conversation

Extend gym.py and apps/gym-app/server.py with bounded authenticated journal changes since a revision and a rescan path. Import in the engine with a persisted cursor. Recompute affected sessions on corrections or undo. Match reviews.py eligibility using finished sessions with valid working sets. Store one source key per session. Reconcile a verbal confirmation against matching evidence in either arrival order. Ask on ambiguous matches and keep distinct same-day sessions separate. Guitar lastPracticed supplies a date only. Accept explicit timed practice through activity logging.

Compare imported totals in shadow mode. Switch get_gym_goals, /api/nova/goals, reviews.py, static/journal.js attendance and coach target acceptance to the central service together. Retain journal detail and historical reviews. Handle older offline goal edits through a one-time reviewed import. Cache last verified progress with age offline. Test replay, app-first and voice-first confirmation, failed import, late correction, stale clients and service outage. A10 passes when a real workout confirmed verbally counts once in both screens. On rollback freeze target edits and reconcile versions before restoring a single writer.

### P5-05 · Tasks, reminders and Homework

Build tasks.py and extend schedule.py, automations.py, notifications.py, invitations.py and homework.py. Offer GET/POST /tasks, GET/PATCH by ID and complete, reopen, move and archive actions. Provide /today and /backlog, plus reminder detail and changes through existing inspect_schedule, change_schedule and change_reminder handlers. Support recurrence, occurrence versus series, snooze, reschedule, cancellation and completion. Reuse the existing scheduler and outbox.

Complete a task and invalidate linked pending checks, follow-ups and unsent reminders atomically. Check relevance again at send time. Show already submitted alerts accurately. Preserve past blocks and offer authorized changes to future blocks. Project Homework by source ID with estimate and deadline. Fetch the whole relevant range beyond list_assignments' eight-item summary. Route edits back through Homework. Preserve source zone, recurrence and unknown availability.

Test A11 with more than eight assignments, missed sync, deadline versus planned day, task moved twice to tomorrow, repeated completion, offline Homework, Focus release racing completion and restart with a snoozed item. Roll back the projection and new handlers while keeping existing reminders accessible.

### P5-06 · Calendar identity, sync and safe writes

Extend calendar_service.py, calendar_events.py and the existing engine Unix socket. Keep iCloud credentials in the engine. The current writer rechecks title and interval, validates the iCloud resource and uses If-Match for a single plain event. Preserve that contract for legacy callers. Add opaque event refs, original recurrence identity, local dates, TZID, location, optional place reference, version and freshness to search and list. Represent all-day ends as exclusive. Support approved recurrence creation, series edits and single-instance moves/cancellations with exceptions, preserving unrelated components and time zones.

- Start read-only. Reconcile a bounded past/future window and explicitly tracked items outside it. On complete verified changes, update commitment metadata, affected checks, reminders and stale notification links in one local transaction. Advance the cursor only on success. Treat partial fetches as stale. Confirm deletion before removing links. Recover invalid cursors with a full scan.
- Expose GET /commitments and explicit create, edit, move and cancel commands through the adapter. Bind direct writes to affirmative user intent, scope, selected calendar and a single target. Use a separate approval path for ambiguous authority, cancellations and series changes. Require clarification for ambiguous identity. Retain the invited-event conflict guard until attendee effects can be handled safely.
- Persist intended operation and stable UID before remote work. Re-read source and verify revision, then use conditional writes. On 412 show refreshed differences and request a new decision. After ambiguous timeouts reconcile by identity before retry. Track remote confirmation and local application separately. Re-evaluate dependent checks and report partial outcomes accurately.

Extend tests/test_calendar_service.py with same-title collisions, exceptions across DST, repeated sync, out-of-window moves, external edits, deletes, stale approvals, provider outage and a crash after remote success. Verify both directions in an explicitly selected test calendar from Apple Calendar and NOVA. Roll back to read-only sync, reconcile outstanding receipts and preserve provider changes.

### P5-07 · Class cancellation and wake routine

apps/dashboard/frontend/src/tv-wake.ts schedules Monday/Wednesday 08:45 and Tuesday/Thursday 08:30. components/TvDashboard.tsx checks the blanked display and guards by date in memory. ControlDashboard.tsx also invokes manual wake. Preserve the dashboard zone, blanked check, manual controls and bedroom light settings.

Expose a scoped GET /wake and revisioned routine and single-date override operations. Share one authoritative schedule. Prefer the existing TV executor with a bounded dashboard backend read and durable once-per-date claim. This preserves the blanked-screen behavior and keeps TV availability as a dependency. Migrate current times once and switch the browser timer to consume that schedule, with a last verified snapshot during outages. Verify refreshed kiosk assets before enabling edits. Keep private calendar details behind the gateway.

For A12, cancel one recurring class with approval. Reconcile that instance, apply only the authorized dated offset and report calendar and wake results individually. Recheck competing obligations and revoke stale authorizations. Test unlinked, revoked, duplicate, already-awake, restarted browser, next week unchanged and partial failure using fake light/TV adapters. Verify a safe scheduled override with Luke before physical actuation. Roll back by reconciling outstanding overrides and restoring one executor.

### P5-08 · Feasible planning and conversation policy

Add availability.py and typed read tools alongside planning.py. Use tasks, Homework, busy intervals, commitments, preferences and progress. Compute free windows, latest start, travel and preparation buffers, fixed commitments, dependencies, duration and remaining capacity. Ask for missing travel assumptions. Recheck for overlap before an accepted write. Return feasible options, explicit assumptions and conflicts. Keep proposed blocks tentative until authorized. Keep actual activity independent of calendar plans.

Apply the personal choice rule in §0.1 in bootstrap.py and test both live delegation and text through pipeline.py. For A15, when asked to choose between a holy hour and gym, use the exact response “I'm sorry, I can't make that decision for you. I can provide you with relevant facts, but I cannot make the decision for you.” Present neutral facts as requested. Verify ordinary technical recommendations and execution of explicitly chosen routines. Test no available slot, overlapping obligations, dependency cycles, missing estimates and external change between proposal and acceptance. Disable planning suggestions independently if inputs are stale.

### P5-09 · Home and release acceptance

Build Goals & Habits and Tasks & Reminders in apps/dashboard/frontend/src/nova-home/ alongside Conversation.tsx, index.tsx, home.html and transition.css. Deliver each screen with its service milestone. Show daily/weekly history, pause controls, actual timeline, plan comparison, Today, backlog, estimates and reminder controls. Preserve Schedule inspection, push destinations, voice/text transitions and Home scrolling. Test at phone and laptop sizes with keyboard, slow response, stale data, refresh, interrupted saves and restricted devices.

| Spec | Milestones | Automated evidence to collect | Device acceptance to capture |
| --- | --- | --- | --- |
| §5.1, A10 | 01–04, 09 | Gym journal, progress and dedup tests | Recover sync, log and confirm once, compare both apps, change next week and pause |
| §5.1, A11 | 05, 08–09 | Task, Homework and outbox race tests | Estimate, find time, move tomorrow, restart, complete, verify silence |
| §5.2, A12 | 06–09 | CalDAV, reconciliation and wake tests | External move and one class cancellation, verify linked override and following week |
| §5.2, A15 | 08–09 | Both model paths and scheduling constraints | Personal choice, technical advice and explicit scheduling |
| A24 | 01–09 | Replay, conflict, restore, outage and access tests | Reconnect, inspect status and verify single effects |

## Release, verification and rollback

1. Run Gym recovery first as an isolated release. Establish reproducible fixtures and baseline timings. Run Python tests in apps/gym-app, node test_training.mjs and test_phone.cjs against disposable state. Run the assistant suite from apps/assistant with uv run --no-project --with-requirements requirements.txt --with pytest --with pytest-asyncio python -m pytest -q. From the root run bash scripts/nova-smoke.sh and npm run build --prefix apps/dashboard/frontend. Include new suites in smoke coverage. Exercise the real authenticated paths on staging. Measure p50/p95 for Home, voice startup, due-time lag, import and calendar refresh under the same workload before and after.
2. Rehearse on isolated copies with external sends, calendar writes and actuators disabled. Compare table counts, source IDs, duplicates, orphan links, due times and goal histories. Reapply, interrupt and resume migration, then rehearse rollback. Recheck the backup tooling includes new records. Keep unrelated data and credentials out of the checkout.
3. Before live migration, confirm independent access and active conversations. Retain image IDs, configuration, routes and a fresh encrypted, quiesced NOVA and Gym checkpoint. Verify isolated decryption, integrity, foreign keys and counts. Hold scheduler and integration writers, stop gateway writes and apply offline migration. Start the matched gateway and held engine, verify marker, schema, revision, registry, scope denials and existing features. Stage Gym, dashboard and validated Caddy routes. Release one writer per feature after shadow comparisons. Monitor due reminders, provider conflicts and duplicate submissions.
4. On integrity failure, unexpected writes, doubled counts or a voice regression, hold new writers and preserve post-cutover state. Prefer disabling individual features on the compatible pair. For schema rollback restore the matched marker, databases, images and routes together after reconciling intervening entries. Check provider state, submitted pushes, Gym IDs and wake claims before resuming. Verify voice, text, Home, approvals, reminders, Gym logging and readiness.
5. Record before/after counts, actual commands, results, deploy revision, performance and phone/laptop evidence separately in the ledger by milestone. Stop at the Phase 5 gate until app and NOVA goal totals agree, tasks persist through live operations, safe two-way calendar sync passes and the timeline distinguishes actual activity from plans. Review unresolved items with Luke before Phase 6.

## Staged implementation notes · December 22

The aggregate gateway read is GET /api/v2/plan. Home sends authenticated changes through POST /api/v2/plan/{change_plan|change_schedule|archive_goal} and existing dispatch policy. Gym reads GET /api/v2/gym-progress. The TV uses /api/v2/tv-wake for a durable daily claim. Keep the old TV bundle on the prior release until the new route is verified. Never run two wake timers.

After the offline upgrade and before releasing interactive writes, verify Gym serves /api/nova/attendance and the selected primary device still has Gym read and planning read/write. Run the following in the gateway container, compare source IDs, dates and counts with Gym and repeat to verify idempotence.

    python -m app.phase5_setup --gym

The engine command below pins the five approved calendar names to unique resource hashes. Leave it unrun until ready for direct writes. Preserve calendar/direct.json with the checkpoint and remove the grant on rollback if it was newly introduced. Tests must use a separate disposable calendar named by Luke. None has been designated.

    python -m app.phase5_setup --direct-calendars Spiritual Personal Work School 'BYX Brotherhood'

A missing instance retains its links and blocks affected free-time suggestions until resolved. A confirmed cancellation can adjust an explicitly authorized linked date. Calendar writes record intent in calendar_operations before submission. On pending operations, hold retries and compare provider UID, version, exceptions and local links before resolving. Confirmed records indicate provider success only. Do not clear the table to retry. Series edits with existing exceptions fail closed.

### Remaining before gate review

- Replace the bounded seven-day refresh with coverage for tracked items outside the window. Complete provider deletion verification, recovery for unresolved writes and independent local application tracking. Validate iCloud ETags, recurring exceptions and both directions of edits on the disposable calendar.
- Import Gym on demand in this build. Verify ongoing corrections and cross-app totals on the matched release. Exercise Homework and task cancellation during actual delivery, and measure performance under the baseline workload.
- Window suggestions use calendar coverage, duration, buffers and a prerequisite. Verify richer planning with multiple dependencies and preferences. Check personal-choice wording through both conversation modes.
- Test TV authentication, competing obligations, offline behavior and recovery before enabling wake changes. A disconnected TV cannot obtain a new claim. Complete device acceptance and rollback checks listed above.


## December 23 policy update

This supersedes earlier approval requirements for reversible calendar changes, goal archives, wake changes and memory corrections. Keep permanent deletion, sensitive Finance, worker changes and protected operations behind one device-bound confirmation. The gateway interprets replies with the text model and offers Home buttons if interpretation fails. A modified proposal requires a fresh decision.

Use schema 5 for device and thread scheduling drafts (30 minutes) and device-owned undo records (30 days). Calendar conflicts include linked blocks and the first 31 days of recurrence. An overlap reply must refer to the same proposal and conflict set. Each provider resource is conditional and may succeed separately. Review partial results against iCloud before retrying. Undo can restore event resources, but cannot recall delivered pushes, reverse physical effects or guarantee restoration of downstream wake and reminder changes.

Before upgrade retain the stopped state and prior images. Rehearse decryption, two upgrades and rollback in an isolated container. Start the paired release on hold, check readiness, update Home and Caddy, then release the engine. For rollback stop both writers, preserve the failed state separately, restore the verified checkpoint and previous images and Caddyfile, then verify readiness and reconcile post-checkpoint provider changes before resuming. Keep live write tests pending a disposable calendar.
