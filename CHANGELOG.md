# Changelog

Meaningful code, API, infrastructure, container and architectural changes. See `AGENTS.md` for what belongs here. Git history holds the full detail.

## Nightly backups to the hard drive

- `scripts/homelab-backup.py` backs up every app's data and the `.env` files to `/srv/media/backups/nightly` at 4:30 AM Eastern, encrypted, and proves each archive restores. NOVA reports a failure. Recovery steps are in [Phase 7](docs/nova/PHASE_7.md#nightly-backups).
- The timer runs an installed copy in `~/.local/lib/homelab-backup`. Run `install` again after changing the script.

## Theme test page

- `apps/dashboard/frontend/theme-lab/` is a temporary page for choosing one look for NOVA and every app. It uses sample data and changes nothing live. It runs as the `nova-theme-lab` container on the Tailscale address, port 8099, with its files and saved choices in `~/.local/share/nova-theme-lab`. Remove both once a look is chosen.
- The main address shows five black and red front pages based on circuit boards (`hardware.js`), with pictures drawn by `art.js` and kept in `art/`. Eighteen earlier phone pages (`signal.js`, `fronts.js`) are at `/earlier`, and the first six looks are at `/first`. Build both with `build.py` and serve them with `serve.py`.

## NOVA V2 Phases 6.2–6.5

- Schema 7 adds check-in decisions to events.db and visuals with their revisions to conversations.db. Stop the gateway and engine, take a checkpoint and migrate before starting the pair.
- Add morning, evening, weekly and adaptive check-ins that reason over calendar, goals, tasks, homework and gym records. All start in `preview`, which records decisions without notifying. Change modes in Home under Schedule or with `update_setting`. `review_day` answers what happened today from evidence.
- Add visuals drawn in the background by the engine. `create_visual`, `revise_visual`, `list_visuals` and `cancel_visual` use the new `nova.visuals` scope. Edits apply to named parts and keep every earlier version.
- Run generated interactive programs only in a terminable worker inside an opaque-origin frame that proves its isolation on each device first. Turn off with `NOVA_INTERACTIVE_VISUALS=0`, or all visuals with `NOVA_VISUALS=0`, in both stacks.
- Add exact Caddy routes for `/api/v2/checkins` and `/api/v2/artifacts`. Architecture visuals use the reviewed `apps/assistant/app/topology.yaml`.

## Tests on GitHub

- Every push runs `scripts/test.sh` and a secret scan on GitHub's machines. Run the same suites locally. `main` deploys only after they pass.
- The deploy job no longer runs `git reset --hard`. It stops if the homelab checkout is on another branch or has uncommitted work.
- Stop tracking 7,113 installed package files from the theology frontend. `npm ci` restores them.

## NOVA V2 diagram layout and movement

- Diagrams drag, pinch, scroll and zoom, with a Fit button. A diagram that is fully in view leaves page scrolling alone.
- `layout.ts` replaces the curved links. Links run in lanes between parts and never cross one. Gaps grow to fit labels, and boxes to fit names. Every size is in `look.ts`. `test_layout.mjs` checks hundreds of layouts for overlaps.
- Drawing rules ask for sentence case, fewer labels and one-way arrows. Older visuals are capitalized when shown.
- `visual-lab/` builds a temporary page for tuning the look. It is not running. Luke kept the default look, so the container was removed on 2026-12-28.

## Pi-hole boot fix

- Host setting `/etc/sysctl.d/90-pihole-boot.conf` lets Pi-hole start before Tailscale has its address. It lives outside this repository, so recreate it when rebuilding the host. See the [DNS recovery notes](docs/nova/PHASE_0.md#dns-and-independent-recovery).

## NOVA V2 live visuals

- Visuals build on screen part by part. The engine reads the model's unfinished answer, checks each complete part and stores the state. The gateway sends it on the existing `/api/v2/jobs/stream` as `visual` events. Edits use the same path, so changes to the open visual are visible as they happen. No schema change. Release the gateway, engine and dashboard together.
- Reopen any saved visual. Voice has its own Visuals button, and `show_visual` opens one on the requesting phone through an `open-visual` event. `list_visuals` accepts search words.
- NOVA is told which visual is on screen and extends it as an explanation continues. Changes can be asked for while the first drawing is still arriving. First answers use light reasoning, and rejected ones get more.
- Check with `scripts/nova-visual-judgment.py`, `scripts/nova-visual-samples.py` and the two dashboard browser tests.

## NOVA V2 visual judgment

- NOVA decides for itself when a visual adds to an explanation and draws it without asking. Explicit requests always draw, and "no visuals" lasts for the conversation. The rules are `VISUALS` and `VOICE_VISUALS` in `bootstrap.py` and reach only devices with `nova.visuals`. No schema change. Release the gateway and engine together.
- Add the `nova_architecture_change` source, which starts from the reviewed topology and may add the parts the user describes. A visual that cannot start no longer replaces the spoken explanation. Check the judgment with `scripts/nova-visual-judgment.py`.

## NOVA V2 Phase 6.1.1

- Stop repeated confirmations. A casual "yeah" now approves even when NOVA paraphrased the question. Homework and guitar deletions run directly when the user's words clearly request the item, controlled by `ask: unclear` in the capability index. Finance, coding and protected operations still ask once.
- Forget memories on a clear request, handle every fact named in one request, and cover facts held in the profile. Report scheduled removal accurately. The approval record never stores the forgotten text.
- Forgetting applies to saved memory only and never edits conversation transcripts. The recap says that something was forgotten without saying what. Release the dashboard for the updated Home prompt.
- Apply a correction that arrives after a voice request has already run, and match spoken course names across plurals. No schema change. Release the gateway and engine together.
- Report confirmed steps when a multi-step voice request stops early, including rejected steps, open questions, partial calendar writes, provider failures and expired leases. No schema change. Release the gateway and engine together.
- Keep `NOVA_CLIENT_DELEGATION=primary` in `compose/assistant/.env` during the phone trial so recreating the gateway preserves the voice mode. Clear it to return new sessions to Responses mode.
- Allow GPT-Live to acknowledge a delegated command briefly while background execution proceeds. When the result is already ready, go straight to the outcome.
- Share short-lived app references across voice and text within a device thread. Infer routine details using current app state, corrections and learned preferences. Keep the selected phone on client delegation.
- Resolve Homework subjects, support another Gym set and partial Finance edits, match calendar title words, and streamline lighting follow-ups. Deploy Finance before the paired gateway and engine. Schema stays at 6.

## NOVA V2 Phase 6.1 candidate

- Resolve unique spoken Homework course numbers against the catalog and report rejected assignment details. Route polite commands with an explicit light room and state directly.

- Add opt-in GPT-Live client delegation, a gateway job supervisor, scoped result delivery and Home request replacement. Preserve independent approvals and calendar drafts in one thread.
- Schema 6 changes nova.db and requires a paired assistant and engine release. Rehearse the encrypted checkpoint before upgrading. See [the Phase 6 runbook](docs/nova/PHASE_6.md) for controls, timing checks and recovery.

## NOVA V2 Phase 5

Text and voice tool declarations now explicitly preserve optional fields. Creating a personal task in text can omit its ID while the gateway continues to validate arguments.

NOVA now gives voice, its tool backend and text a compact local agenda through tomorrow for devices with calendar read access. The briefing uses the existing iCloud snapshot and falls back to lookups when coverage or freshness is insufficient. Scheduling retains the live overlap check.

Schema 5 adds 30-minute scheduling drafts, linked prep and travel, conditional calendar changes and 30-day action history. Home exposes device-bound confirmations and undo. Routine calendar changes use category context with a Personal fallback and ask about conflicts. Protected actions accept one natural confirmation or a Home decision. Upgrade the gateway and engine together with writers stopped. See the Phase 5 recovery notes.

Gym uses retained event counts after maintenance merges and validates offline recovery batches atomically. Journal merges now require explicit maintenance. Preserve the phone outbox and server backup during recovery.

The staged Phase 5 release upgrades events.db to schema 4 and adds Home planning, linked tasks and reminders, Gym attendance import, calendar projections, conditional calendar changes and dated TV wake claims. Release the gateway and engine together with Gym, dashboard and Caddy. Follow docs/nova/PHASE_5.md before enabling writers. The Gym sync repair can run independently.

Keep identical pending calendar approvals stable and report the outcome after a spoken decision. Use task-linked reminders when the user asks to be reminded about a task.

## NOVA V2 Phase 4

NOVA Home now closes the current voice or text window after a final reply or prolonged inactivity. The scoped close_session tool accepts clear sign-offs and preserves conversation history. New speech cancels a pending farewell. Text keeps unsent drafts open.

Close promptly after the spoken completion confirmation even when the peer omits its playback-finished event.

Return Home through the X transition when a check-in voice session ends. Start closing after NOVA’s completed reply is done playing.

Recognizes explicit check-in completion commands directly in the active invitation, so a model cannot mistake them for reminder-plan edits.

Completing the active check-in now closes its text or voice session after confirmation and keeps the thread in history.

A check-in opens with its invitation in text and requests a spoken opening after the voice connection is ready.

Text and voice now explain the invitation when the user greets NOVA from a check-in.

Due events gated on Focus can run when Focus is already off. The outbox still checks Focus at delivery.

Scheduled reasoning accepts server-calculated delays and expiry durations from chat.

Chat now reports rejected schedule edits and stops repeating the same rejected request.

Restores scrolling in the NOVA Home panel on portrait phones when content extends below the viewport.

Fixes a provider request rejection that prevented scheduled reasoning from producing a check-in. The event runner now requests a strict response schema.

Extends the existing event queue and Notify outbox with recurring clock rules, manual travel zones, conditional and due-time reasoning, invitation follow-ups and Home schedule inspection. Release the gateway and engine together. Older engines cannot interpret the new event metadata. See [Phase 4 release and recovery](docs/nova/PHASE_4.md).

## NOVA V2 Phase 3 · local candidate

Adds device-owned voice and text threads, saved-turn recall, Home chat, evidence-backed memory edits, usage reporting, bounded first-audio capture and an offline export importer. The paired gateway and engine require schema and protocol 3. See [Phase 3 recovery and acceptance](docs/nova/PHASE_3.md). Existing Phase 2 services remain live. Automatic association stays disabled after the synthetic quality check.

## NOVA V2 Phase 2 · local candidate

Home gains Gym routing and a selected iPhone destination. Gym and Homework use the Focus-aware outbox. Adds scoped app and telemetry tools, approved conditional calendar changes, check-in cards and Investments render recovery. Requires paired gateway and engine migration, app checkpoints and separate service credentials. [Release and recovery](docs/nova/PHASE_2.md). No deployment.

## NOVA V2 Phase 1 · local only

- Added device-bound approval decisions, durable jobs, scoped replay, Home status and cancellation. The existing WebRTC, push-to-talk and app routes remain available.
- Added [offline migration and recovery tooling](docs/nova/PHASE_1.md) for profile, model, evidence and rules. Production still uses the old stores. A new full checkpoint and coordinated release are required.
- Held shared engine builds, added a maintenance mode and version checks, and restricted the runner's effective allowlist. Live policy drift remains until the separately approved rollout.

## NOVA V2 Phase 0

- Restricted automatic deployment to the eight routine stacks. Worker, Home Assistant and Portainer now require manual action. Missing diff bases fail the deploy job.
- Added local smoke checks, a SQLite backup and isolated restore rehearsal, and the [Phase 0 audit and recovery notes](docs/nova/PHASE_0.md). Restored Pi-hole connectivity on the host with an approved start and bridge reconnection. Boot recovery remains open.
- Added database-only backups and verified the retained encrypted Nova archive in an isolated restore. A separate full checkpoint is still needed before production migrations.

## NOVA personal automations

- Added user-directed Markdown rules, dated plan updates, scoped reminder tools, and background reconciliation into the Focus-aware push queue. Expanded validated runtime settings for planning and delivery.
- Reworked the root README around NOVA’s voice, tools, memory, scheduling, apps, and deployment architecture.

## NOVA Home frontend

- Matched the NOVA Home background to the installed app theme and kept the launcher and voice controls within the phone viewport. Homepage voice uses Learning Grove’s default Cedar voice, drives the circuit pulses from live audio, and displays current voice activity and the latest gateway tool.

- NOVA Home starts live voice through the gateway using the signed-in device’s existing voice permissions. The voice screen displays live captions and ends the session when closed.

- NOVA Home fills the viewport with a continuous dark green background and adapts its launcher tiles and voice preview to the available screen space.

- The dashboard root uses the animated NOVA Home launcher with live service status, the Gym shortcut, and the animated voice screen. The TV and kiosk routes retain their dedicated displays.

- Slowed the NOVA TV circuit backplane so amber signal dots travel four times slower along the traces, for smoother motion on low-refresh displays.

## Gym journal development stack
- Added a Gym shortcut to Nova Home’s Apps list with a live status indicator.
- Reworked the five Gym tabs with a black and cobalt interface, icon navigation and a workout-first Home layout.
- Home shows daily attendance and previews the selected workout with an estimated duration from setup, set and rest times.

- Gym Compose monitors journal database readiness. The Gym image includes a verified online SQLite snapshot command and the runbook covers restoration and rollback.

- Gym startup can run a one-shot `GYM_MAINTENANCE` hook (inspect or merge duplicate finished Push sessions on the same local Wednesday). Merges write a timestamped SQLite backup before altering the journal and log structured `GYM_MAINTENANCE` lines for verification; clear the env var after a successful merge.

- Weekly Gym delivery starts with the configured first Sunday. Older archived reviews remain accessible in Progress, where attendance, working sets and estimated strength are shown alongside the summary.

- Gym records side and missed reps separately from completed reps. A zero-rep attempt stays in history and contributes no working sets, recovery restriction, attendance, or strength estimate.

- Train shows the current working-set number, the corresponding previous set, adjustable reps and available load increments. Optional notes persist with each set. Weekly availability supports editing and removing individual visits.

- Added a loopback-only workout journal with a SQLite event log, offline phone shell, original routine seeds and timestamp-based session timers. Deployment and Nova routing require separate approval.

- Added time-budgeted planning, editable routines and exercise mappings, corrected-set analytics, coaching and weekly report storage. The optional provider and push transports read service configuration. Nova now declares scoped reads for training goals and the archived review.
- Activated gym.home.arpa in Pi-hole and Caddy with the app.gym sign-in gate and documented durable deployment, backup, report delivery reconciliation and rollback.

## NOVA TV data access

- NOVA TV mirrors Finance, Homework, Guitar and Theology under the shared hostname. Mirror navigation stays within each app’s path and its existing device scope.
- The TV finance panel retries unavailable summaries sooner.

## NOVA iPhone navigation

- Added a top-right Home icon styled to each NOVA app. The app headers account for the phone’s top safe area, and the Finance menu sits at the bottom of the dynamic viewport.
- Aligned Guitar’s NOVA shortcut with its Home heading and added extra top clearance in Finance, Theology and Learning Grove.

## NOVA app sections

- Added same-origin Learning Grove, Theology, Guitar, and Finance sections to NOVA. Existing standalone hosts, scoped access, Guitar and Finance deep links, cast paths, and Learning Grove voice endpoints are preserved.

## NOVA Home Screen pilot

- Added the NOVA install identity, icon, and dashboard at `nova.home.arpa`. The routed Homework subsection keeps its own authorization scope and can use one NOVA push subscription after phone acceptance. The existing Homework hostname and default push target remain available for migration.

## Homework Web Push signing

- Fixed Notify signing with its existing persisted VAPID key. The key and current subscriptions can be reused. Provider failures log the error class or response status without subscription URLs.

## Nova calendar search and event creation

- Added live title search across iCloud calendars beyond the rolling snapshot, named calendar discovery, and approved event creation in an explicitly named calendar. CalDAV credentials stay with nova-engine.

## Nova Phases 4 and 5 — homework delivery and planning inputs

- Nova-engine refreshes a week of appointments across all approved iCloud calendars. The gateway exposes a scoped, read-only lookup by local date with snapshot freshness.

- Added a local iCloud CalDAV discovery check using credentials in the private engine environment.

- Added a durable homework notification queue, global phone-reported Focus state, release-time relevance checks, push submission history and a Homework device opt-in. Notify is now a protected stack in deployment and ops policy. Engine delivery requires the existing notify token.
- Added scoped Learning Grove goal reads, authenticated named place events, and a local reviewed-excerpt importer for ChatGPT conversations. See docs/nova/STATUS.md for rollout and pending decisions.

## Nova Phase 6 — worker follow-up and monitoring

- Added scoped Kuma webhook intake, durable debounced health transitions, and read-only monitor diagnostics. The engine records confirmed changes in the Nova events database.
- Added worker job and protected request lookups. Worker change jobs can hand back an approval request ID. Ops-runner records interrupted and timed-out protected operations as unknown so their outcomes can be investigated before any further action.

## Nova Phase 3 (in progress)

- nova-engine schedules local evening homework checks in `/srv/appdata/nova/events.db`, retries unknown results until the next slot, and cancels later checks after confirming zero open assignments due at 11:59 PM. The engine reaches homework-app on the existing edge network. Delivery is pending Phase 4.

## 2026-11-25 — Nova Phase 2: live voice and memory (applied the same evening)

- **Live voice**: GPT Live conversations from Nova's web page (`POST /api/live/start`, `/api/live/{id}/end`, `GET /api/live/{id}`). The gateway holds the OpenAI key and a server-side sideband per session; all tool calls run through the gateway's dispatcher with scopes, approvals and audit. Push-to-talk is unchanged.
- **Budget**: per-session usage and cost in `conversations.db`; warning at $25/month, new live sessions refused above $40 (`VOICE_BUDGET_WARN_USD`, `VOICE_BUDGET_LIMIT_USD`); `GET /api/usage`. Sessions end after 2 minutes of silence or 30 minutes (`LIVE_IDLE_END_SECONDS`, `LIVE_MAX_MINUTES`).
- **Shared bootstrap** for live and push-to-talk: rules, capability summary, persona, profile, user-model summary, time, recent conversation summaries.
- **Durable conversations** with full-text search; **observations** (`history/observations.jsonl`, append-only, labelled by evidence type); **user model** (`context/user-model.md`, versioned).
- **`nova-config.yaml`**: validated settings Nova may change on request (planner time, planning window, weekly review, voice). Budget and models stay in `.env`.
- New capabilities: `search_memory`, `read_user_model`, `recent_conversations`, `note_observation`, `get_settings`, `update_setting`.
- **New `nova-engine` stack** (routine, auto-deployed): post-session memory pass and idle-conversation cleanup. Added to `ROUTINE_STACKS` in ops-runner (effective at its next manual rebuild).
- Web page renamed Nova, installable as a home-screen app (manifest and icons).

## 2026-11-25 — Nova Phase 1b: app lockdown (applied)

- Pi-hole left unchanged: the running container differs from `compose/pihole` (LAN DNS binding, missing `.env`). Its admin UI stays on port 8080 with its own password.
- Raspberry Pi nightstand client retired; `pi-wake` credential revoked.

- New `nova-auth` service: per-device sign-in for app hostnames through Caddy `forward_auth`, one sign-in per device at `auth.home.arpa`, per-app scopes (`app.finance`, `app.home`, …), bearer credentials for scripts.
- App ports (finance, guitar, theology, homework, learning, notify, dashboard, Uptime Kuma, Nova gateway) bind to `127.0.0.1`; Caddy and internal callers use container names on the new internal `edge` network. Plain-HTTP app hosts redirect to HTTPS.
- Device registry moves to `/srv/appdata/nova/auth/devices.db` (automatic migration) with a rollback journal so `nova-auth` can mount it read-only.
- `scripts/deploy.sh` never auto-deploys `nova-auth`.

## 2026-11-25 — Nova Phase 1: trusted gateway (deployed; legacy shared token revoked)

- **Gateway (`apps/assistant`)**: per-device revocable credentials with scopes (`devices.db`, CLI `python -m app.devices`); the shared token is imported once as `legacy-shared`, and the public default is refused unless `ALLOW_DEFAULT_LEGACY_TOKEN=true`. Query-string tokens removed; WebSockets use single-use tickets.
- **Capability registry** `apps/assistant/app/capabilities.yaml` with scope, policy and effect per tool; model tools and the bootstrap summary are generated from it per device. Dispatcher enforces scope, argument schema and policy on every call.
- **Approvals**: single-use, bound to arguments, device, session and expiry. Resolved only by the user's next utterance or a UI tap; the model cannot approve.
- **Audit**: append-only `logs/operations.jsonl` (actions, auth failures, denials, approvals, with request IDs and redaction) and `logs/state-changes.jsonl` (persona/profile diffs with evidence).
- **Context**: persona split into `persona.md` and `profile.md` under `/srv/appdata/nova/context`, rewritten rather than appended, with every previous version kept.
- **New `agent-worker`** stack: the Cursor agent moved out of the voice container; no Docker socket; read-only `ask_worker` queries with bounded wait; idempotent job ids.
- **New `ops-runner`** stack: sole holder of the Docker socket; routine stacks run directly, protected stacks need a gateway-relayed approval, `ops-runner` and `agent-worker` are manual-only.
- **Deploy gating**: `scripts/deploy.sh` no longer auto-deploys `caddy`, `dashboard`, `pihole`, `assistant` or `ops-runner`; it lists them as skipped.
- `assistant` no longer mounts the repo or the Docker socket; state moves to `/srv/appdata/nova`.
- Fixed: the Cursor edit popup always showed because its CSS overrode `hidden`. Web UI files are now served with `Cache-Control: no-cache` so browsers pick up fixes.
- Web UI saves the device credential in the browser, accepts a one-time `/#token=…` link, and shows which device it is signed in as.
- Fixed: a light *status* question could change the lights. The pre-existing light nudge told the model to call a light-changing tool whenever a message mentioned lights. It now fires only when the model claims a change without calling any tool.
- Deployed 2026-11-25 02:48 UTC: `ops-runner`, `agent-worker`, `nova-internal` network, and the new gateway (still accepting the legacy token). Rollback image: `assistant-assistant:pre-phase1`.

## 2026-11-25

- Added root `AGENTS.md` with the Nova-critical runtime dependency inventory, approval rules, recovery path and capability-index maintenance rules.
- Added `docs/OPERATIONS_POLICY.md` (what an operations agent may do automatically versus with approval) and `docs/nova/IMPLEMENTATION_PLAN.md` (Nova V1 inventory, decisions and phases).
- Baseline: services as listed in `README.md`, plus `assistant` (port 8006, deployed manually), `notify` (8008) and `learning-app` (8009). No runtime changes.

## Phase 2 phone acceptance fixes

Gym opens on Train and its Home link returns to NOVA Home. Operators can queue labeled Homework and Gym samples through the normal Focus and phone selection checks without creating an assignment or a review.
