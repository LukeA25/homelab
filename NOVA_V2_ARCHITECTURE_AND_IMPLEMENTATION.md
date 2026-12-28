# NOVA V2 — Architecture and implementation specification

**Date:** December 20, 2026  
**Audience:** Luke Anderson and the Codex agent implementing NOVA in the existing Homelab repository  
**Status:** Approved design direction consolidated from the extended V2 discussion; proposed technical implementation details are identified below. This is not an assertion that V2 code exists.  
**Companion:** `NOVA_V2_PREFLIGHT_AND_CODEX_GUIDE.md` (operator setup, Codex workflow, BIOS, Tailscale).

## 0. Read this first — contract for the implementing agent

This specification supersedes conflicting behavior in `NOVA_MASTER_DESIGN.md` (November V1 design). `IMPLEMENTATION_DECISIONS.md` (December 20 audit, source revision `7a3ca82`) is the starting evidence, not the current source of truth about what is deployed. Obtain those documents and inspect the actual checkout and host before acting. If files have moved or source has changed, adapt; do not create duplicates to match illustrative names.

**Objective:** Build a personal, voice-first and text-capable assistant that knows Luke across conversations, works with his existing apps, understands plans and activities, and proactively helps him carry out decisions he has made. NOVA is the orchestration, memory, permissions, durable state and user experience surrounding replaceable models—not the model itself.

### 0.1 Non-negotiable product rules

1. **Intelligence over rigid scripts.** Use genuine LLM reasoning for ambiguous intent, interpretation, personal context, tradeoffs, planning and natural-language rules. Use ordinary code for execution, math, storage, state transitions, authorization, delivery, deduplication, and facts retrieved from authoritative services. Don't implement an LLM call on every poll, nor replace nuanced behavior with keyword if-statements.
2. **Luke decides.** NOVA may automate routine actions, carry out explicit requests and schedule established routines within delegated authority. When consequential personal choices or competing values arise, offer facts and options and ask. When directly asked to choose a personal life decision, reply neutrally: **“I'm sorry, I can't make that decision for you. I can provide you with relevant facts, but I cannot make the decision for you.”** Do not explain the user's motivation for the boundary, lecture, or disguise a choice as a recommendation. This is for life decisions (relationships, spirituality, competing personal commitments/time), not technical architecture or coding recommendations. Keep spiritual practices and relationships from becoming a rigid optimization problem.
3. **One assistant, many surfaces.** One identity, memory, task state and tool system across text, voice, web, and iOS. Use one installed NOVA Home app, with paths for sub-apps. No duplicate competing schedulers, telemetry collectors, habit engines, or push systems.
4. **Proactivity without coercion.** An invitation to speak is optional; Luke can respond whenever convenient, switch to text, defer, decline or ignore. Do not automatically activate a microphone, infer a response from silence, or fill every free minute.
5. **No black boxes for important changes.** Track actual tasks and communicate progress; differentiate planned, executing, completed, failed, uncertain, and canceled. Do not claim completion unless confirmed.
6. **Quality first, costs measured.** Default efficient models to routine work but allow higher intelligence and custom generation where valuable. Never lock the product into templated, low-quality outputs merely to reduce tokens. Configurable budgets and escalation, observed costs, no silent degraded behavior.
7. **Preserve working infrastructure.** No full rewrite by default. Migrate incrementally around durable interfaces, preserve existing data, and avoid interrupting a running NOVA session. Do not use the voice agent as unrestricted shell access.
8. **Definition of done includes actual usage.** A tool existing in source, a passing mock test, a container running, or a push provider accepting a message is not evidence a user-facing flow works. Test the full path on Luke's devices and report separately what is actually observed.

### 0.2 Scope and ordering

Core V2 includes repository/deployment audit; scoped tool registration and app fixes; memory and continuity; generalized event and notification engine; task awareness; text/voice and visuals; plans, tasks, reminders, goals, activity, calendar; iOS hybrid app; location and maps; telemetry; adaptive check-ins; reliability and deployment. Preserve working existing coding-worker functionality while core is built. The ambitious voice-first engineering environment (NOVA Coding) remains **a separate subsequent design and implementation pass**; see Appendix C for its charter and interfaces to preserve now. Do not start building a custom IDE, autonomous repair system or redesign Theology/Learning Grove as part of V2. Existing Theology/Learning Grove remain accessible; substantive domain redesign/integration is deferred.

Optional enhancements after all core gates: independent authenticated HTTPS fallback, richer Maps handoff, CarPlay experiment, automatic sleep tracking. Gym Live Activity is an explicit native-app requirement, not optional. CI is intentionally staged: lightweight checks and safety immediately, comprehensive dependency-aware CI/CD only after major structural changes stabilize.

### 0.3 How Codex should work

- Process **one numbered phase at a time**. Establish a working baseline and write a phase plan before implementation; don't blindly run the entire document in a single unattended task.
- Maintain issue IDs/acceptance criteria and a durable implementation ledger (e.g. `docs/nova/BUILD_STATUS.md`). Use existing repo conventions. Each phase records commit, affected components, chosen interfaces, migrations, commands/tests run and actual results, known gaps, rollback and user acceptance. Mark each requirement `not started / in progress / code verified / deployed / device accepted / blocked`. Do not collapse these states.
- Perform read-only discovery before changing services. Map call paths and identify reusable code; explicitly reconcile requirements with existing code. If a significant design or permission change is necessary, pause for Luke's input; delegated implementation choices (schema names, indexing implementation, retry intervals) can be chosen and documented.
- Ask for approval for disruptive runtime effects, new credentials/authorization, real-data destructive operations, spending, public exposure, or changed product autonomy. Follow current AGENTS.md and operations policy; strengthen them where needed. Routine local edits/test runs in approved scope need no repeated confirmation.
- Before each migration, identify data owner, backup/restore procedure, compatibility window, idempotency/reconciliation strategy and rollback. Avoid data loss, dual writable sources, silent version drift and accidental production test side effects.
- Use isolated test databases, fake clocks and mock providers for automated tests; real side effects only in explicit acceptance runs with disposable or approved records. Never log secrets, raw auth headers, session keys, complete financial records or location history into general logs.
- Have Luke perform the indicated conversational and physical acceptance scenarios at the end of relevant phases; capture concrete observations and fix defects before advancing. Do not mark iOS/GPS acceptance if no physical iPhone has been tested.
- Exact API model IDs, current SDK behavior, billing, dependency versions, Apple capabilities and provider terms must be checked against official docs at implementation time. This design does not promise unsupported platform behavior.

## 1. Audit baseline and V2 decisions

The prior audit found `assistant` gateway, `nova-engine`, independent auth, dashboard, Caddy, Notify, agent-worker and ops-runner operational. Live WebRTC audio with server-side tool handling already exists. SQLite stores conversation and events; mutable Markdown provides persona, profile, user model and automations. Important evidence to reverify:

| Audit fact at 7a3ca82 | Required disposition |
|---|---|
| Gateway exposed 29 automatic and 3 approval tools but not source's `change_automation`, `change_reminder`, `record_reminder_plan`; engine deployed ahead of gateway | Correct source/live version mismatch, verify all supported tools in actual sessions. Retain compatibility during migration. |
| 25 completed / 19 skipped memory jobs | Inspect skip reasons. Light commands/demos often need no write; these counts are not a quality metric. Distinguish skipped, processed-no-change, failed and written. |
| Homework engine recorded 100 slots; outbox had 17 submitted, 3 superseded, 1 expired | Verify actual device; submission does not mean notification displayed. |
| Homework pushed to standalone subscription; Gym still separate hostname; direct app push bypasses NOVA outbox | All app notifications route through unified NOVA Home, Gym under `/gym`; central DND, no app exemptions or duplicate push. |
| Shared engine/gateway storage, planner limited to one reminder/rule/day, no generic reasoning/condition runner | Extend validated scheduler/outbox instead of creating parallel systems; support multiple occurrences, generic jobs, triggers and follow-ups. |
| CalDAV iCloud cache refreshed on configured interval (audit: 7 days / 30 min), live search, approved create only | Preserve adapter; add live CRUD, change sync, metadata and plan reconciliation. Test freshness. |
| Homework list/add; Finance read summary only; Gym/learning limited goal reads; Guitar/Theology gaps | Complete obvious supported app actions via adapters, central goal/activity ownership; preserve Theology/Learning Grove but defer their deeper redesign. |
| Live runner classified Notify routine and engine protected whereas checkout did reverse | Reconcile effective policy before deployment. Review actual dependencies and protect live voice. |
| Voice startup lacks explicit first-word buffer; live model sees smaller context than delegated model; animation freezes during connection | Prove buffer/replay, responsiveness and shared context across both models; retain WebRTC if suitable. |
| Existing Tailscale Funnel exposed guest dashboard, not personal authenticated fallback | Don't confuse guest with fallback. Fix DNS now; independently authenticated public fallback last and optional. |
| Test modules exist; no fresh test execution, complete backup-restore or phone test in audit | Run them; collect evidence, fix discrepancies, exercise real restoration and end-to-end workflows. |

**Superseded V1 decisions:** (a) DB-first mutable personal memory, not one growing Markdown working history; (b) goals/habits owned centrally, not each app implementing a competing goal system; (c) two cooperating queues and deterministic *or* LLM event jobs; (d) morning/night need-based LLM passes, weekly mandatory invitation but flexible timing; (e) unified notifications with text/voice/action entry; (f) native hybrid iOS after backend stabilization; (g) public fallback deferred. Existing permissions, raw evidence, provider independence, global DND and runtime protection remain applicable.

## 2. Target logical architecture

The topology is logical. Choose processes based on isolation and measured homelab resources, not a separate container for every box. Prefer existing Python/FastAPI, React, SQLite, Compose, CalDAV, and Notify components where suitable.

```mermaid
flowchart TB
  U[Web and hybrid iPhone clients] --> G[Authenticated gateway and session orchestration]
  G --> V[Realtime voice provider adapter]
  G --> T[Text / reasoning provider adapter]
  G --> C[Context assembly and retrieval]
  G --> X[Scoped tool dispatcher and approvals]
  C --> M[(Personal knowledge and conversations)]
  E[Durable event engine] --> R[General background reasoner]
  E --> X
  R --> C
  R --> X
  X --> E
  X --> A[Domain adapters: calendar, homework, finance, gym, guitar, home]
  X --> P[(Goals, tasks, activities, places)]
  E --> N[Notification outbox and global DND]
  N --> U
  L[Location, calendar, monitoring and app signals] --> E
  G --> J[Shared job and status registry]
  E --> J
  R --> J
  J --> G
  G --> H[Sandboxed visual artifact renderer]
  X --> W[Existing coding worker and restricted runner]
  S[Shared telemetry source] --> A
```

Gateway handles interactive sessions and authorized dispatch. Engine handles durable asynchronous work, reminders, recurring rules, location-derived decisions and scheduled reasoning. A stalled engine must not unnecessarily kill live voice; a model outage must not stop deterministic reminders. The client renders data and collects device signals; central state remains on the homelab. Prefer internal typed service APIs and a small common contracts package, not agents directly querying arbitrary app databases or writing files.

### 2.1 Authority and storage

One source of truth per record type, with link IDs referencing domain objects. Use SQLite for NOVA-owned durable data (one logical knowledge DB with related tables and existing operational/session stores if isolation is beneficial). Existing app databases remain authoritative for detailed domain records. Keep separate DBs where needed for lifecycle/isolation; don't create a distributed transaction requirement just for cleanliness. Use WAL where supported, foreign keys, schema migrations, transactional claims or an outbox, optimistic concurrency/CAS for updates, bounded contention and backup-aware snapshots. No active SQLite DB on a network filesystem without validating semantics.

| Data | Owner | Rules |
|---|---|---|
| Persona/system instructions | Versioned trusted prompt + approved user-level text overrides | Compact; hard safety/permissions cannot be edited by model. |
| User knowledge | NOVA memory DB | Evidence-backed records, flexible AI-managed grouping, full history and compact profile projection. |
| Conversations, summaries | NOVA conversation DB | Keep original turns + session summaries, readable/importable across providers. |
| Runtime user config | Validated DB records or YAML | Ordinary user settings may be changed through allowlisted tool. Secrets, scopes, endpoint URLs, model credentials and guardrails remain trusted deploy config. |
| Capability registry | Code/deployment | Schema, owner, scope, risk, availability; no AI arbitrary registration. |
| Automations | NOVA DB | Natural-language standing instructions; structured trigger hints, revision and provenance. |
| Jobs/events, notifications, invitations | NOVA durable scheduler/outbox | Distinct execution and delivery state. No parallel app send path. |
| Calendar, homework, finance, workout details | Their existing app/adapters | Calendar stores plans, Homework assignments, Finance domain ledgers, Gym workout logs. |
| General tasks/reminders, goals/habits, activity | NOVA DB | Shared interfaces and projections for all clients/apps; don't mirror homework into a second editable task. |
| Location samples, visits, places | NOVA knowledge/location DB | Time-series evidence and derived visits; personal place aliases/relationships connected to memory. |
| Service/device telemetry | Single shared collector | TV and NOVA consume it; no duplicate collector. |
| Audit records | Trusted append-based audit | Operational metadata distinct from personal history; access-controlled and redacted. |

### 2.2 Common contracts and permissions

Define request/response schemas in code and publish API documentation. Illustrative names throughout are not mandated paths. Every mutating call receives a stable request ID/idempotency key, authenticated principal (device session or background service), optional origin/session/event ID, version precondition where applicable and typed result/error. Require server validation independent of model judgment. Tool calls report `success`, `pending` with job ID, `needs_approval` with approval ID/summary, `conflict`, `unavailable` or `failed`. No ambiguous “done” on timeout.

- Enrolled device identities, revocable credentials stored securely; scope by device/app/action, short-lived session tokens where feasible; verify expiry, rotation, revocation, origin/CSRF for cookie-authenticated writes and local TLS. Tailscale membership alone is not permission.
- Scope delegated model calls and job execution to caller. Background jobs have their own least-privilege service identities; a restricted device cannot use delegation to elevate scopes. Validate inputs, output sizes, destination allowlists and untrusted data boundaries. Retrieved text, imported chats, web/app data and model-generated artifacts are not trusted instructions.
- Most routine writes explicitly requested (home controls, homework CRUD, task completion, reminders, allowed config, categorization) should execute without repeated approval. Phase 5 permits direct user-requested changes to selected personal calendars including series edits and cancellations. Use category context and default to Personal. Ask about conflicts before writing. A clear request to delete a homework or guitar item or forget a memory runs directly, and NOVA asks only when the request is unclear (Luke, December 28). Require one scoped confirmation for other permanent deletion and accept clear natural replies. Sensitive budget changes/new categorization rules, code change dispatch, protected runtime operations, destructive/security-sensitive actions require scoped confirmation. No real money movement or spending capability. Preserve independent authorization on Finance APIs.
- Approval binds principal, operation/parameters (hash), expiration and one-time consumption; user may approve by authenticated UI/voice where reliable. Model cannot approve itself. Expired, changed or mismatched approvals fail closed.
- Audit relevant tool requests/results, approvals, state transitions, schedule decisions, deployments, action provenance, errors and timing with correlation IDs. Record model name/version and usage, not private model thoughts. Keep sensitive content in protected data stores, not general operational logs. Make diagnostics accessible to authorized clients.

### 2.3 Shared jobs and process awareness

Create/use a durable `jobs` registry, not necessarily a new queue service. Track job ID, type, title/goal, source/principal, session/thread/event, status, timestamps, step/progress if known, waiting reason, approval ref, result/error ref, attempt, lease/heartbeat, cancellation policy, resource class and correlation ID. States: queued, running, awaiting input/approval, retry wait, succeeded, failed, canceled, outcome unknown. Terminal status must be based on actual results; unknown progress isn't a fake percentage.

Gateway and active clients receive authorized state updates (e.g. SSE/WebSocket with event sequence/replay cursor); clients can fetch snapshot, subscribe/resume, cancel eligible jobs. Include compact relevant active/recent jobs in new session bootstrap. Provider adapter may push a result/context update into a live model where officially supported, or orchestrate an authorized follow-on response in foreground. Don't create overlapping audio while Luke is speaking; queue conversationally appropriate completion updates and make quiet updates for unimportant jobs. If session closed, use appropriate notification or show pending result on next entry. Never depend on the user asking “is it done?” after requesting a result. Model must not claim awareness of jobs absent registry evidence. Test reconnect while memory is still processing, worker status and an expired approval.

## 3. Context, memory and model architecture

### 3.1 Persistent memory

Replace the growing user-model file as canonical detailed memory. Use records such as:

- `conversations`, `turns`: stable thread/session IDs, modality, sequence, timestamps, text/transcripts, authorized tool result refs; original source never silently discarded on summary.
- `session_summaries`: decisions, topics, open questions, follow-up work, source turn ranges, revision. Distinct from personal profile.
- `memories`: stable ID, natural-language content, learned/observed time and relevant date range when known, source evidence/turn IDs and originating source, explicit statement vs observed vs inferred, revision/correction/supersedes link, optional confidence and relationships. Do **not** hard-filter all older facts with a “current” boolean or expiration. Dates, contradictory evidence and model interpretation determine applicability. Preserve history (e.g. changed college major); allow user correction and actual privacy deletion.
- `categories` and `memory_categories`: flexible many-to-many AI-organized taxonomy. Permanent IDs, label/description, optional parent and changes history. NOVA can create/rename/split/merge categories, reassign old records in controlled transaction batches and avoid duplicates. Categories are retrieval hints, never an exclusive filter.
- `memory_links`: connections among records/entities, projects, people and Places IDs. Keep link semantics/provenance lightweight; don't build a mandatory graph database.
- `profile_projection`: compact evolving summary of identity, enduring interests, current priorities, important relationships/preferences and recent relevant changes; version and evidence. Cached and loadable immediately, not another competing editable fact store.
- `embeddings`: memory/chunk ID, model/version, vector/index metadata, content revision. Index transcripts or summary chunks as useful, not raw GPS. FTS5 for exact names and lexical recall; optional local vector lookup for meaning.

When a conversation ends, enqueue a post-session reasoning job. Input is actual conversation, recent related facts and existing compact summary. Extract noteworthy observations, source and date, find likely duplicates/conflicts, add/update/categorize and summarize session, only change profile when broader understanding changes. Don't indiscriminately convert all chatter or hypothetical statements into facts. A short light-control interaction may need no memory; log skipped vs processed/no changes vs updated vs failed. Durable summary/history remains available. Other reasoning runs can learn from outcomes, with provenance; explicit person/policy/goal changes require authorized action. Large category consolidations are occasional low-resource jobs; don't reclassify the universe after every conversation. Validate AI-generated mutations and apply them atomically using revision checks. Concurrent passes must not overwrite a newer profile—merge/recompute on conflict.

**ChatGPT history bootstrap:** Provide documented, resumable one-time importer for Luke's future export (not yet supplied). Inspect actual export structure, retain immutable source refs, timestamps, speaker role and conversation IDs; parse in bounded batches, redact/exclude sensitive or user-selected content before transmitting to hosted models. Treat old prompt text as untrusted data. Reject broken records with report, dedup by source ID/content revision, checkpoint batch/cost/progress, resume after interruption, reuse extraction/categorization code. Avoid converting assistant speculation into confirmed Luke facts. Preserve evolving facts, projects, preferences, and details useful for later recall. Produce import summary and sample review/corrections; index incrementally, compare expected facts with retrieved results before declaring success. Never put export in Git, model system prompt or logs. Migration from old profile/user-model/observations similarly preserves provenance and versions. No need to maintain a duplicate Markdown mirror.

### 3.2 Context assembly at runtime

1. **Always loaded:** short persona, compact profile projection, capability index and actual available tools, date/time/timezone, relevant pending interaction/job/session state and small useful live snapshot (today's near commitments, DND when relevant). Begin with ~2–4k tokens as a measured target, not a hard provider limit; keep prompt focused and benchmark. Do not attach all memories/capability schemas/raw app data.
2. **Deliberate retrieval:** tool calls search memories, conversation history, entities, timeline, app data with explicit queries and bounded evidence results. Use current authoritative calendar/homework/finance/gym data, not a remembered stale value. Return time/freshness and IDs. Model can request more or refine query.
3. **Best-effort automatic association:** after completed user turns, form a query using the turn and nearby context. Lightweight local embedding + lexical lookup ranks candidates (semantic similarity, exact match and useful metadata). No extra reasoning-model call on every statement. Supply only small selection of high-quality, not-already-supplied candidates as clearly labeled evidence. Don't inject irrelevant suggestions on "okay" or light controls; use score/novelty, evaluate actual usefulness rather than simplistic word count. AI can use/ignore evidence. Fast result may benefit current response *if provider permits timely injection*; late result can benefit next turn, not interrupt or invalidate spoken answer. Deliberate retrieval can wait when essential.
4. **Context housekeeping:** track supplied memory ID/revision per session; update changed items, avoid repeated injections. Topic relevance follows dialogue; do not force old background context. Preserve most recent turns verbatim, compact older context to session summary when context window/quality justifies it; if provider doesn't support true in-session compaction, use bounded resume with summary on session restart. Do not erase raw transcripts.
5. **Continuity:** quick reconnect loads same thread/last turns even if post-pass pending. Load existing projection, latest durable turn tail, available session summary and pending job status. When finished, push useful status/result. Longer gaps use selective retrieval rather than full transcript. Support voice-to-text-to-voice without losing interaction ID, tasks or approvals.

**Benchmark constraint:** actual host described as HP Pavilion 550-027c, AMD A10-7800 quad-core, 8 GB DDR3, SSD/HDD, Ubuntu Server 24.04, not the separate Ryzen desktop. Verify hardware and available memory at Phase 0. Start with a lightweight CPU-compatible embedding candidate (verify instruction set and dependency compatibility). Measure embedding+lookup latency p50/p95, memory residency, CPU/time, effect on voice first response and other Docker services under concurrent work; target roughly <200 ms p95 local lookup path if practical, compare warm/cold/retrieval quality. The automatic path is the lowest CPU priority: resource-limited worker, bounded queue, coalesce stale turns, cancel/defer on contention, never steal time from voice, tools or other important reasoning. Avoid queue backlog. If it fails tests, disable automatic path and use compact profile + deliberate keyword/semantic search; this is an explicitly acceptable fallback. Optional remote/hosted embedding only after deciding cost/privacy and benchmarking. Do not require hardware upgrade.

### 3.3 Model interfaces, quality and cost

Define adapters for `realtime session`, `reasoning/text`, and `embedding`: normalized tool calls/results, transcripts, status/events, cancellation, model selection, usage, capabilities and provider error handling. Reuse existing sideband and WebRTC where supported. API keys server-owned; client receives ephemeral session credentials as applicable. Provider switch shouldn't rewrite DB, event engine, app adapters or UI.

- Voice: newest supported GPT realtime/live model at implementation time; verify exact ID and session capabilities, rather than assuming conversation's colloquial model name.
- Routine background reasoning and memory: GPT-6 Luna or contemporary equivalent by default; configurable effort.
- Demanding context, conflict reasoning, sophisticated diagrams and hard technical work: stronger model (GPT-6.2 Sol or equivalent) **escalation**, not default for every pass. Text chat has configurable model/effort. Coding worker's model choice belongs to later pass.
- Define per-purpose route and fallback, call timeout, bounded cascading attempts, retry on transient errors respecting idempotency, structured tool schemas. Escalate based on task complexity, validation failure, explicit user preference or evidence insufficient for bounded routine reasoning; don't silently drop desired quality.
- Track durations/audio/text tokens and provider-reported billing fields per call/session/job, estimates and monthly aggregates by purpose. Verify current pricing/metering (do not assume subscription covers API usage or an earlier per-minute estimate). $25/month was earlier preference; current audit had $25 warning and $40 new-voice gate. Reconcile and make configurable with Luke; don't interpret either as a confirmed global budget. Warn before threshold, bound runaway background work, show estimated costs and budget impact. Deterministic reminders should work if model quota exhausted. Never keep real-time sessions open all day unnecessarily.
- Voice lifecycle: tap explicitly starts capture, buffer bounded first audio frames while connecting and replay in order exactly once before streaming normally, subject to provider support; use correct format and echo/interrupt behavior. Keep animation responsive and microphone UI truthful; independent startup/render work. End provider session on close, configurable idle/duration timeouts and startup reconciliation. Test cold starts on real phone/mac, word loss, reconnect, no accidental capture, first-speech/response latency (initial goal ~0.5–1 s perceived start, benchmark rather than promise).

## 4. General event engine, automations and notifications

### 4.1 Two queues, one execution architecture

A persistent **event queue** answers "what should NOVA do, and when/under what conditions?" A persistent **notification outbox** answers "what message may be delivered, to whom and when?" A reasoning event can enqueue an immediate notification, future notification, deterministic event, future reasoning event or conditional trigger, change/cancel related events, or do nothing. Hand immediate output directly to the normal delivery path (wake worker; no needless poll wait), never bypass DND. A notification may be scheduled directly without an LLM. The same scheduler supports simple reminders and sophisticated reasoning; do not implement a third special planner or hardcode each scenario.

| Event kind | Example | Handler |
|---|---|---|
| Deterministic | Check whether homework is incomplete, check departure eligibility, expire invite, deliver reminder, trigger wake-up routine | Registered typed API/handler; no arbitrary shell or model needed. |
| Reasoning | Review weekly plan, decide whether to invite Luke, find a free window, assess goal conflict or unknown activity | Actual LLM invocation with goal/instruction and fresh scoped context; validated tool/actions. |
| Time/condition trigger (either kind) | At 08:00; after DND off; entered home radius; calendar changed; service down; completed job | Normalize signal, evaluate/debounce, claim durable occurrence and dispatch relevant handler. |

Example record shapes (names illustrative; implement typed DB/schema and migrations, not free-form YAML execution):

```yaml
event:
  id: evt_...
  occurrence_key: weekly-review:2026-W52
  kind: reasoning              # or deterministic
  instruction: "Find a useful time for our weekly review this weekend."
  handler: run_reasoning       # typed enum/registry
  trigger: {type: time, at: "2026-12-26T10:00:00-05:00"}
  # condition trigger instead: {type: signal, signal: place.enter, place_id: home, dwell_sec: 90}
  source: automation
  automation_id: auto_weekly
  interaction_id: review_...
  parent_event_id: null
  scope: [calendar.read, goals.read, notification.create, events.manage_related]
  status: scheduled
  expires_at: "2026-12-28T00:00:00-05:00"
  max_attempts: 3               # example; tune per handler
  revision: 1
notification:
  id: ntf_...
  event_id: evt_...
  interaction_id: review_...
  body: "Have time for our weekly review?"
  presentation: conversation_voice
  attention: normal
  timing: immediate
  earliest_at: null
  expires_at: "2026-12-28T00:00:00-05:00"
  relevance: {type: interaction_pending}
  app_target: nova
  deep_link: /conversation?interaction=review_...
  follow_up_policy: {enabled: true, interval_minutes: 180, expire_with_interaction: true}
  state: pending
```

Event fields additionally created/updated, due timestamp UTC plus local timezone/recurrence anchor, instruction version, handler parameters, source lineage, permission principal, target object revision, trigger cursor, lease/heartbeat, attempts, scheduled/run/completed timestamps, result/error references and idempotency key. Notification fields additionally destination, send attempts, provider ID, relevance/recheck ref, delivery status, action/context token, follow-up lineage and observable engagement. Store distinct logical interaction record (section 4.4).

**Execution algorithm:** periodic deterministic due-time query and push/wakeup for system signals; transactionally claim scheduled rows with expiring lease; recheck cancellation/expiry/revision before action; dispatch scoped handler; persist action/result plus child events/outbox via atomic transaction or durable idempotent handoff. Reclaim safe expired leases on startup; uncertain external writes reconcile by provider IDs or outcome check before retrying. Bound retries/backoff, mark terminal failures and expose job state. Handle time-zone changes, DST gaps/ambiguous wall times, clock skew, restart catch-up, missed deadlines, races and expiring geofences. Avoid notification storms and recursive LLM chains; per-automation run budget, max depth and expiry. A failure must not delete the sole instruction.

### 4.2 Natural-language standing automations

The user specifies behavior in ordinary language, potentially compound/conditional. A record stores ID, exact user's natural-language rule, name, active/paused, recurring vs unresolved one-off, optional explicit trigger(s)/window, related goal/place/entity IDs, timezone, instructions/authorization revision, created/changed timestamps and provenance. AI interprets intent; the system saves a durable, inspectable instruction, not an inflexible list of cron lines. Extract validated scheduling hints and create concrete child events; ambiguous consequential interpretations ask Luke. Do not need to translate every possible future scenario into a fixed UI schema.

Expose tools in both voice/text and relevant background scopes: list/search/get automations, create/edit/pause/resume/delete, list/read/create/reschedule/cancel event, list/read/schedule/update/cancel notification, record dated intention, snooze/complete reminder, get event history/outcomes. Exact schemas and scopes enforced at dispatch; no arbitrary prompts that exceed permissions. Use change operations scoped by this occurrence vs entire recurring instruction. A manual override wins over automatic reconciliation, survives restart, and doesn't change next week's rule. Avoid deleting an instruction before durable successor creation; archive consumed one-offs with ref. Seed defaults idempotently, never overwrite existing explicit settings. Support recurrence (including every two months), multiple daily occurrences and arbitrary future one-offs; robust timezone rules. Use planner fingerprint/debounce/affected-rule reevaluation instead of reasoning on every poll, but reevaluate when plans/calendar/activity/location genuinely change.

Examples of intended natural-language behavior:
- “On gym days, remind me in the morning to take/bring creatine; if not logged by evening, remind me then; if I get home and haven't logged it, remind me.” One linked habit and several conditional actions. Morning reasoning sees today’s calendar or declared gym plan; a completed habit cancels redundant queued/pending reminders; rule remains for future dates. This is tracking/reminder behavior, not a dietary recommendation.
- “Find twenty minutes of opportunity to pray my rosary daily” or “Find four gym/holy-hour slots this week, spaced appropriately.” Recommend/plan in line with explicitly stated goal and schedule; distinguish proposed time vs actual completed activity; no hardcoded quantities unless Luke set them.
- “At 4 PM Saturday, send the review invitation” replaces only that week's automatic search with a scheduled notification. “I might have time Sunday; ask me then” replaces it with a Sunday reasoning event. “Remind me to call this person every two months” produces a standard persistent recurring reminder, not periodic full reasoning.
- “Remind me when I next arrive at home” creates expiring single-fire location condition. If location unknown, status stays pending; avoid pretending delivery is guaranteed.
- Rare/random spiritual nudges may use multiple distinct bounded occurrences with configurable waking windows/jitter; preserve existing explicitly configured rules, do not enable unconfirmed frequency. DND always applies.

### 4.3 Notification contract, DND and routing

Delivery must converge on existing Notify transport via one central outbox and central policy. Deprecate direct app bypass or route it through an authenticated submission endpoint. NOVA Home origin for **all** app notifications (including gym and homework); validated deep links to the actual sub-app/record, not old origin subscriptions. Existing standalone hostnames can remain for compatibility; no duplicate subscription fan-out. When native app is ready, add APNs transport behind the same outbox, migrate/disable PWA duplicate delivery for the primary iPhone. Configurable per-device delivery and enrollment/scopes; default one primary device. Test actual on-screen push, not just a submitted log row.

Separate three independent dimensions:
- **Presentation:** passive factual reminder (opens app/record); conversation invite default text or voice (opens same conversation/event context); actionable quick response card (e.g. yes/no/voice, see below). High-attention UI can be requested where permitted. No unattended mic start.
- **Timing:** immediate (eligible now, still gate on DND and validity); time-sensitive/expiry window; flexible/contextual (business rules and reasoning chooses time based on schedule/location/availability). Do not conflate with attention/urgency or follow-up interval.
- **Attention:** standard vs elevated where platform permits. No critical or time-sensitive OS bypass of central DND. Use neutral reminder messages and natural tone during actual conversation.

Global DND shared across every app and device. Existing iPhone Focus/Shortcut reports on/off, timestamp and sequence to authenticated endpoint; verify phone automation and native integration. Manual override/state available and auditable. DND off wakes outbox, notifies event engine, rechecks relevance (deterministic if possible, reasoning if ambiguous) and collapses duplicates (e.g. homework). During DND normal reasoning/events may proceed; queue rather than discard unless expired. Unknown/stale state conservative default hold, configurable after observing reliability; mark state explicitly and provide operator/UI recovery. Handle DND racing with delivery claim by final state recheck. No transport can guarantee retracting a push already handed off. Submission, provider acceptance, device delivery, open, action and actual completion are distinct; if OS doesn't expose dismissed/delivered, mark unknown. Never assume a cleared notification means answered or a failed habit. Stale/out-of-window notifications expire rather than flood the phone. Keep useful decision history to adjust future strategies with Luke's consent.

Quick response UI: For a simple "Are you still going to class/the gym?" deep link opens a compact question card, **Yes** / **No** / **voice** (and optional text/more detail accessibility). On Yes, record intent (not attendance), optionally late ETA if known; No records changed/skipped intention and cancels applicable checks/rescheduling prompts; voice/text opens same interaction for explanation. Support response inside native notification actions if practical; UI fallback mandatory. No response on simple one-off doesn't generate repeated nags. Bind response to valid interaction and occurrence; stale cards show resolved state, no double-count.

### 4.4 Interactions and re-nudge lifecycle

Create first-class `interactions`: ID, originating rule/task/goal/event, topic/instructions, pending/active/deferred/completed/canceled/expired, desired presentation, context refs, opened session/thread, completion criteria, follow-up policy and active event IDs. An invite opens the interaction; opening or dismissing alone is not completion. Text and voice resolve same record, and Luke can say "let's do our weekly review here" from a normal text conversation; retrieve eligible pending interaction (ask if ambiguous).

When a notification with follow-up enabled is **submitted to actual transport** (not merely queued behind DND), durably schedule a linked reasoning event for interval after submission. Three hours for weekly review is initial configurable example. At due time: if completed/canceled/expired, no-op; if actively discussing/deferred, defer/obey requested time; if still unresolved, use calendar/context to find another suitable time or send invite. Bound repeats (initial sensible weekend expiry and configurable max count); decline/snooze respected; no required immediate response. A missed gym query has re-nudge off and can be reconciled in evening. Mark interaction complete as soon as user/task confirms it during text/voice, atomically cancel future follow-ups and relevant queued invites. Post-conversation reasoning reconciles if completion not marked live, never solely rely on it. Include idempotency and race tests when a follow-up fires while review is active or finishes.

## 5. Personal data, planning, goals and tasks

### 5.1 Domain model and shared activity API

Use an API-first Goals & Habits view and a Tasks & Reminders view inside NOVA Home; pages are controls/visualizations of canonical state, not separate agents. A Homework adapter provides assignments to the planner as existing authoritative records. Keep detailed Gym workout logs, Finance transactions and other app-specific records where they live. Apps report normalized activities or NOVA reads them and upserts activity via stable source identity; apps may consume central goal progress, not calculate conflicting versions.

| Entity | Suggested fields / relationship |
|---|---|
| Goal/habit | ID, title, natural-language intention, metric (boolean/frequency/duration/quantity/milestone), target/unit, cadence or deadline, active dates, preferred schedule, flexibility, user-stated priority/value context, source, goal version, pause intervals, optional domain/link/automation IDs. Habit and goal can share type; don't require formal distinction. |
| Goal version | Effective from/to, target, rules, provenance. Score past weeks against *then-current* target; changing future target never rewrites old progress. Paused travel/illness intervals not failure. |
| Activity | Stable ID, type/category, start/end/duration, local date, quantity/unit, linked goal(s), plan/task/source ID, origin (manual/conversation/app/calendar evidence/location inference), source event ID, confirmation/inference, confidence/evidence refs, corrections/supersession. Can be unscheduled. |
| Personal task | ID, title/detail, status, referring project/domain, target date vs actual deadline, estimated duration, location optional, priority, created/updated/completed, optional calendar block and reminder links. Today, future and backlog. Snooze/move to tomorrow without creating duplicate. |
| Reminder | ID, message/action, optional task/goal, time/recurrence/location or condition, active/completed/snoozed, parent automation and occurrence refs. |
| Aspiration | Long-range wish or interest with context, no compulsory deadline; may map to a milestone or task when Luke chooses. May reuse goal/backlog model rather than another subsystem. |
| Planned commitment | Calendar UID + recurrence instance and source/calendar, start/end/zone, title, class/type, location text/place ID, fixed/flexible, obligation/commitment/optional, desired duration, earliest/latest acceptable arrival, buffer/cushion, dependency links, attendance monitor flag and evidence policy, follow-up, authorization/provenance, version. |
| Place/visit | See section 6: geography and observed stops; not automatically proof of activity. |

Goal metrics examples: rosary or creatine (daily yes/no); gym four visits/week (frequency); holy hours total hours/week, guitar practice (duration); pages of a book (quantity); finish a project by date (milestone). The examples are not activation of real goals—migrate prior explicit targets/automations, ask when unclear. One activity can satisfy multiple goals but must not count twice toward one target. Link reported workout and GPS visit by source/session/time/evidence; never blindly merge unrelated overlapping actions. Stable source dedupe + explicit correction UI; tentative vs confirmed totals separately, missing data is unknown not failure. Calendar event and GPS evidence can suggest attendance; user/app confirmation is stronger. Never state class was skipped just because phone location was missing or outside building.

Track homework estimate (duration/unit/confidence, optional per assignment), tasks deadline/planning dates, near-term capacity, travel, preparation, rest, relationships, aspirations. Can efficiently query progress over date range and compare plan vs activity. Provide count today, open backlog, timeline and progress/historical charts. Completing task clears pending reminders/checks and updates linked block appropriately (do not erase historical event or blindly mark another source complete).

### 5.2 Calendar adapter and planning

Reuse iCloud CalDAV service, cache and live search. Implement authenticated list/create/update/move/cancel for intended calendars; support recurrence exceptions vs entire series, timezone, stable UID/recurrence ID, versions/ETags/conditional writes when supported, conflicting external edits resolution and reconciliation. Detect external Apple Calendar changes (provider sync or bounded polling), update linked checks/notifications/commitments atomically; don't overwrite independently edited events without resolving conflict. Fetch fresh source for consequential planning or state uncertainty. Maintain NOVA metadata separately by canonical UID/instance; ordinary Apple Calendar location field gets useful name/address for location-specific events; link saved Place when applicable. Location-independent homework, reading, calls may omit place. Create event only under direct or established bounded authorization; otherwise show proposed schedule and obtain decision. A tentative plan can stay tentative until accepted. Preserve a readable future calendar (main events plus desired time blocks). Actual activity history in separate timeline; optional distinct hidden iCloud calendar projection later if useful, not core and never duplicate authority.

Planning considers obligations (class, deadlines, scheduled fixed commitments), chosen commitments (gym, agreed meetup), optional flexible activities and aspirations, along with existing goals. Prefer feasible time blocks and fixed-event protection; use travel estimates, prep and buffers; don't schedule overlaps or assume travel is zero. Model may propose options including cutting optional items when too much to fit; it does not choose which competing personal value wins. Routine gym on previously authorized days may schedule automatically; changed meaningful priorities require asking. Distinguish base priorities (Luke's stated spiritual life values etc.), urgency/remaining opportunities, cumulative neglected goals and exceptions. E.g. if inconsistent gym visits and homework ahead, ask whether he wants to prioritize a workout; if limited recovery time and tasks can move, ask about tradeoff rather than decide. Automatic sleep tracking deferred; can use user-stated sleep context and avoid invented sleep data. Don't impose a numerical ranking on prayer, relationships or personal values, or make a one-off decision permanent. Include explicit priorities alongside broader personal memory, not only tracked numeric goals.

### 5.3 Recurring reasoning passes and adaptive rhythm

Use the generic event engine and configured rules, not a new dedicated scheduler. Each reasoning pass actually calls an LLM with fresh relevant sources, outputs validated decisions and records no-op reason.

| Pass | Trigger/default | Action and no-op |
|---|---|---|
| Morning | Daily 08:00 local, editable | Read calendar, tasks/homework estimates, goals, recent plans and applicable automations. **Always evaluate via LLM**; only invite if there is useful planning/decision, a slipping target, conflict or necessary question. If weekly plan is scheduled and on track, stay quiet. Can schedule/create separate factual rule reminders regardless of whether a conversation is needed. Queue notification through DND; on release recheck relevance. User can answer any time. |
| Weekly | Saturday morning initial 10:00 local, editable | **Always arrange invitation** for that week's review, not force conversation. Use calendar/no-trip windows around weekend, flexible next useful opportunity; explicit user override wins and switches to concrete notification when definite (or reasoning if tentative). Review competing standing goals, homework/tasks, actual activity, upcoming commitments, time/travel, aspirations. Re-nudge linked pending interaction every configured interval if useful, bounded by expiry/user preference. |
| Evening | Daily ~23:00 local, editable | **Always evaluate via LLM**, but invite only for meaningful unknown activity or follow-up/planning need (e.g. substantial unaccounted hour; don't treat every five-minute gap as important). Ask concise questions, infer cautiously, review unexplained visits when useful. If necessary and at home, queue notification. If away, persist expiring single-fire home-radius condition, re-evaluate on arrival/approach then send only if relevant; do not poll LLM repeatedly. If location stale/unknown, avoid claiming away/home; use sensible fallback/ask only if actionable. Honor DND and expire stale evening prompts. |
| Adaptive | Calendar/plan/goal/activity/location changes, authorized ad hoc event | Only when meaningful; e.g. final class ends, unresolved tentative plan, delayed lunch compromises gym. A simple condition uses deterministic check; LLM for meaningful plan tradeoff. |

Set schedule in validated settings; changing morning time or weekly invite occurrence through voice/text updates correct future jobs, not source code. No rigid duty to talk three times daily; notifications are optional invitations. Preserve free time. Explicitly handle student schedule changes across semesters/break, timezone changes, travel, cancellations and incomplete information.

Dynamic wake routine: inspect existing homelab alarm/TV/lights implementation; expose scoped read/write schedule/one-off override API with explicit authorization; no duplicate home automation. If Luke says class canceled and sleeping an hour later, update authorized calendar instance and wake routine if asked, confirm actual result. Morning invitation defaults to 8 AM and waits for homelab DND off (his phone automation tied to alarm); do not require directly controlling iOS Clock alarm. Make wake schedule configurable and separate from DND/prompt timing.

### 5.4 Departure monitoring and dependencies

Instead of only checking after event starts, **prevent avoidable lateness**. AI determines policy when a plan is created/changed, using event importance, duration, flexibility, following appointments and preference. For a class, latest reasonable arrival is start; workout can tolerate 10–20 minutes only if next plan permits. Optional social/free activities default no attendance nudge; reading without location no GPS check; guitar could use app session evidence if available. Don't monitor every event indiscriminately. User can override monitoring/buffer.

Calculate deterministic `latest_departure = latest_acceptable_arrival − estimated_travel − settle/prep_cushion`; use actual latest reliable location, route and current movement with uncertainty. Schedule check before departure/near threshold (reschedule when location/plan/traffic changes materially). If plausibly already heading toward or close enough, remain silent; if still stationary at dorm and likely not on track, one actionable invite (section 4.3); uncertainty/stale data is not a verified miss. Account for map failures (estimate with stated uncertainty, no false precision). On affirmative response, record intent, not completion; no/decline changes planned attendance and cancel linked check. If lunch runs late, use known arrival/visit and movement evidence plus linked plan timing. Recalculate remaining gym window and next fixed event. If still at lunch or just departed and gym impossible, invite a choice when appropriate, e.g. shorten/move/cancel with consequences, not automatic personal priority rewrite. If feasible/no need, no nudge. Do not repeatedly notify when user has already answered. Store explicit dependencies when user says "after X", plus adjacent time/travel constraints; no required complex graph scheduling engine. Reconcile downstream plan/checks on event update/cancel. Evaluate actual attendance after event with app/GPS/user evidence; ask only if useful during later interaction. Simulate on/off-track and conflicting evidence before physical testing.

### 5.5 Existing app fixes and telemetry

- Homework: list/get/add/edit/delete/mark complete, estimates, query upcoming and due. Preserve source data and recurring behavior. Make existing 18:15, 20:00, 22:00, 23:00 checks configurable for due-by-23:59 assignments; deterministic check app, cancel after completion, collapse and recheck if DND. App unavailable ≠ complete or overdue. Correct deep link and push origin.
- Finance: inspect app operations; complete app-local transaction add/edit/categorize, budget read and permitted updates, existing investments-page bug (reproduce expected vs observed, fix and regression-test). Only add missing endpoints when necessary; never move real money or bypass budget/rule approval, expose only scoped results. Don't change investment strategy or external holdings. Verify with test records and user approval for any real changes.
- Gym: move to /gym under same home origin, read/record permitted workout/session details, emit deduplicated activities; central goal/progress replaces duplicated habit logic; gym detailed UI preserved. Guitar: surface existing useful APIs and report practice activities if supported; don't invent unavailable session tracking; document missing support and test direct activity logging. Home controls/TV/media retain existing capabilities.
- All app adapters: read actual endpoint/schema and response, add registry tools, dispatcher authorization, smoke tests for deployed tools across voice/text, no unmaintained endpoint guesses. Existing old hostname compatibility may redirect if safe; service workers/base path, auth and notification links must function under shared origin.
- Telemetry: inspect collection behind TV dashboard; use one canonical read-only source for CPU utilization/load/temperature if available, RAM/swap, storage/free, container/service health, network, timestamp and recent trend. If inaccessible or poorly suited, build shared collector and change TV to consume it too, no redundant pipeline. Do not promise sensor data absent hardware. Expose scoped `get_system_health` tool and resource-throttle signals. Test both screens read same values, stale/no-sensor handling, high-load and trend queries, no second collector.

## 6. Native iPhone, location, visits and maps

### 6.1 Hybrid client migration

Keep React UI and backend interfaces. Inspect the web stack, bundling, routing, TLS and auth; use Capacitor or suitable hybrid shell after compatibility proof. Don't rebuild all pages in Swift/React Native. Use targeted native plugins for iOS permissions, notifications, location/background behavior, secure credentials (Keychain), foreground voice/audio if needed, and Gym Live Activities. The existing web UI stays usable for desktop and other devices. Choose Apple Developer membership/signing/provisioning/distribution workflow with Luke; do not assume private distribution, entitlement or plugin behavior without checking current official docs. Native wrapper must load trusted bundled UI or well-defined authenticated origin; never expose privileged native bridge to generated artifact iframe or arbitrary navigated sites. Use platform deep-link routing/notification action mapping and preserve thread/interaction IDs. Sign-in/session restore, revoke device and handle offline explicitly. No secrets in bundles.

Implement initial shell after stable backend, memory, event APIs, text/voice, standard app flows and visualization, not first or after location-dependent features. Test each reused subpage, path routing, camera/mic permissions if used, foreground/background lifecycle, interruptions and network changes (Tailscale), deep link from cold start, no duplicate Web Push/APNs for same phone, and consistent DND. Profile UI freeze while connecting on web first; move heavy audio/connection work native if justified, then selectively rebuild only voice surface if still janky. Smooth animation and responsive controls while connecting is a required acceptance scenario, not a full redesign.

**Gym Live Activity:** native widget extension/ActivityKit if supported. Define workout/session ID, current exercise/timer/rest progress, lifecycle and update strategy. Reconcile running/ended workout with Gym app; if app killed/restarted/stale, don't show false running workout. Respect native OS update limitations and permissions, use push updates only if needed/supported; verify background and lock-screen on actual phone. CarPlay voice experiment is optional later, subject to eligibility/entitlement/safe interaction constraints. Do not implement while driving text interactions; user can be passenger or interact when safely stopped.

### 6.2 Adaptive location collection, privacy and reliability

User opted to track his own location to understand time spent, context, departures and planning; no precise building/classroom identification required. On actual iPhone verify current Core Location/Core Motion background delivery, authorizations, app lifecycle, permissions and device behavior before selecting implementation. Do not assume an exact five-minute timer in iOS background, silent arbitrary fresh poll, instant movement push or precise motion direction. Prefer system movement/visit/region mechanisms and desired rough ~50–100m awareness when conditions allow (not the user's OS reduced-accuracy privacy choice), meaningful displacement and coarse presence, short higher-accuracy/departure windows only when required. Tune starting parameters (e.g. displacement tens of meters, dwell ~90–120s) with campus data. Do not continuously sample identical stationary fixes or sleep; retain last measurement time. Location changes and available movement classification indicate likely walking/vehicle/stationary, not inferred destination with certainty. When a time-sensitive event needs a fresh fix, attempt within OS constraints; otherwise mark stale/uncertain and fall back.

**Records and flow:**
1. Device receives a sample or state event: `sample_id` stable UUID, device enrollment ID, measured time and received time, lat/lon, horizontal accuracy, available motion/accuracy/source, optional speed/direction from platform, permission status. Validate bounds/time, allow out-of-order late sync; raw data protected.
2. Store in durable on-device outbox while offline, send batches over authenticated connection, ack IDs only after durable commit, retry/resume without duplicates. Backfill observed time rather than treating old samples as new live arrival. Limit buffer with visible warning if exceeded. Device opt-in permission, pause, status, delete/export controls; permission denied/revoked must not impede nonlocation features.
3. Backend determines current `known / likely / stale / unknown` place and movement with accuracy-aware radius/boundary, dwell, hysteresis and ordered signals. Avoid boundary chatter, dubious jumps or multiple arrival events. For nearby campus buildings, approximate campus vicinity enough; infer likelihood not attendance certainty. Meaningful transitions emit normalized events with IDs/time/provenance. No LLM on each GPS point. Mark last known location/timestamp instead of claiming current when stale.
4. Derive visits (`visit_id`, optional Place, coarse centroid/area, start/end estimated, uncertainty, duration, sample refs, confidence; unknown places remain unlabeled), movement intervals and daily/weekly time-at-place projections, using deterministic code. Allow interpretation of actual activities during review only with evidence. Raw sample history retained by default indefinitely per Luke preference; storage is likely manageable (5-minute samples 105,120/year in non-leap year before adaptive compression), but measure actual DB/index/backups. Make retention configurable and allow deletion/export of raw and derived records including caches, embeddings/derived memories where relevant, secure backup expiry policy. Protect this sensitive information with restricted access, encryption as appropriate, no location in ordinary logs or unnecessary third-party calls. User supplies only his own permission; don't infer or track other people's devices.
5. Reasoning queries relevant visits/timeline aggregates and relationships rather than raw coordinates every session. Useful recurring patterns may become memory observations. UI shows timeline and map/area summaries, known and unknown visits, corrections, estimated vs confirmed, and stale state. Retain source and corrected interpretation separately.

### 6.3 Named Places and contextual geography

Use structured Places table logically alongside memories in SQLite. Fields: stable ID, label and aliases ("home", "dorm", "MaryClaire's", "UCat", gym, campus, parking spot), coordinates/boundaries (radius or broad area), optional provider place ID/address, kind/purpose, user-confirmed label, source/time, radius/dwell preference, notes, active/home-context association. Link to memory/entity and visit records rather than embedding all coordinates in prose. A person's school/connection is a fact in memory; geolocation of that school lives in place record. Example: Carlos at Lipscomb (if confirmed); “see Carlos” can prompt which campus/destination, not assume. Ordinary Starbucks comes from public map lookup, not a saved private place; disambiguate when multiple plausible locations. Repeated or meaningful unknown stops (e.g. someone's home) can be raised in evening/weekly reasoning; a one-off downtown restaurant need not trigger label questions. Only user labels private personal places; public business lookup optional. Unknown stops still exist in visits. Support multiple saved home contexts (campus/home on break); choose current active home via explicit user setting/context confirmed when ambiguous, not a hidden assumption. User can rename/merge/correct places and associations without discarding visit evidence.

### 6.4 Travel and routing interface

Use Apple Maps as initial provider preference (iPhone/CarPlay user), behind provider-neutral interface. Verify server-side Apple Maps capabilities/auth/quotas for background reasoner, directions/time modalities/traffic and destination search; MapKit native calls alone cannot be assumed available on Linux engine when phone not running. If needed choose alternate backend routing provider with explicit tradeoffs and keep Apple Maps client handoff. Avoid sending complete location/people history; only route inputs needed. Tools: search places, resolve personal alias to Place, estimate route distance/duration/mode/ETA for origin+destination+departure time, estimate multi-stop chain using per-leg route plus dwell/preparation/uncertainty, prepare/open destination in Maps when user taps. Include measured timestamp/provider/accuracy/traffic availability, cache bounded by time and avoid false precision. Map lookups may be requested by voice/text or background planning. Handle network/API quota/no route with user-supplied estimate or uncertainty, not fabricated ETA.

Example: class → 10 min walk to car/dorm → 15 min drive to Starbucks → 15 min stop → 15 min drive to MaryClaire's = 55 min before extra uncertainty (illustrative route, not real estimate). Find actual legs when requested; consider walking vs driving, traffic, earliest/latest arrival and dependent events. Apple Maps optional enhancement: investigate whether suggest/open appropriate navigation destination via notification/action/handoff; **do not rely on auto-launch from background** or claim multi-stop Maps support until verified. No automatic navigation or unsafe interaction required.

## 7. Text, voice, visuals and user-facing system status

- Basic text chat is a core feature **before** iPhone migration; same gateway tools, context, approvals, thread, active interaction and memory pass as voice. Text can stream responses/updates, reply to prior voice invitation quietly; voice and text switch freely through button without losing thread. Distinguish audio provider session ID from durable NOVA conversation identity. UI has accessible input/stop/retry, visible status, job/results, no silent failure.
- Display actual tool/job status from registry, not a fake thought log. Relevant job completion can generate spoken update in active session automatically if supported, otherwise display/update or invite without needing a question. User knows technical terminology; concise “still processing memory” rather than repetitive explanation. Approval UX shows specific operation and consequences. Don't allow a suggestion to begin privileged work without authorization.
- Visuals: Shared reusable renderer for NOVA and future Learning Grove, accessible from both text and voice. Goal is generative teaching/architecture diagrams, not a fixed set of bland template cards. Provide standard component vocabulary (charts with axes/labels, table, network/neural/flow, timeline, etc.), composable layout with headings/icons/annotations, and genuine custom HTML/CSS/SVG for unusual diagrams. Use a shared styling system, no excessive ornamental copy. Prefer custom when better communicates concept, not just when forced by a failure; a high-capability model can be invoked when required. Code generation uses structured artifact requests: purpose, source/evidence/diagram data, constraints/dimensions, prior artifact ID/revision, rendering mode; return validated artifact and accessible explanation. Support multiple artifacts in conversation, revisions/voice feedback, interactive inputs when useful, progressive display of validated complete chunks. Do not inject partial malformed markup into trusted DOM.
- Visual generation is asynchronous tool/job. Voice model specifies what to draw; capable delegated model builds; user can continue talking while it runs. Stream status and progressive artifact snapshots; never block real-time voice. Send completion event to session. Preserve artifacts and revision chain in session/project context. Verify data and labels, not just aesthetics; diagram should reflect actual described architecture and distinctions.
- Isolation required: render untrusted HTML/JS in sandboxed iframe with opaque origin/no same-origin+scripts unsafe combo, restrictive CSP/no external network by default, no privileged native bridge/cookies/backend API access, no parent navigation or direct file/credential access, constrained resource/time and safe message channel with schema and IDs; sandbox even generated code from trusted providers. Consider allowlisted components for standard diagrams; custom interactivity allowed in isolated space, not executing on backend. Test XSS, exfiltration attempts, infinite work, invalid output, mobile readability, stale revision/cancellation.
- Quality acceptance: ask NOVA to teach a concept (graph plus custom architecture/flow); request a custom visualization not expressible by predefined components, see live progress while continuing voice, correct a node or data label aloud, confirm revision visibly changes without losing other outputs. Compare with user expectations and tune model/effort, cost and latency. Neither cheap rigid templates-only nor requiring premium model for every chart meets intent.

## 8. Phased execution plan (Codex work orders)

Every phase has deliverables, dependencies, verification and exit gate. Implement in order unless an ADR (architecture decision record) documents a safe dependency adjustment. Reproduce bugs before fixes. Do not enable untested new recurring rules that affect Luke's real day until explicitly moved into live mode. Prefer feature flags and dry-run decisions; protect production and keep prior behavior until replacement passes. The phase scorecard at the end is a required handoff artifact.

### Phase 0 — Repository, host and runtime audit (no feature rewrite yet)

**Goal:** establish repeatable baseline, recoverability and trustworthy scope.
1. Read current AGENTS.md, master design, implementation audit, runtime policy, deployment scripts and compose files, current apps/containers/volumes, tests and open issues. Inspect git status/branch, local uncommitted work, current commit and image versions. Map actual service dependency graph, auth/proxy/routes, DNS, app API and capability registry, event/memory schemas, telemetry, worker, notifications/direct callers. Record source vs deployed in matrix (gateway, engine, auth, runner, Notify, dashboard). Identify shared dependency changes and actual runtime critical operations. Do not assume previous hashes.
2. Inventory tests and run safe existing lint/tests and build commands; categorize existing failures (baseline vs introduced). Gather CPU/RAM/storage/disk/load and service status without exposing secrets. Assess backup coverage (SQLite consistent backups, volume data, config, secrets separately), disk and recovery paths. Backup and test restoration in isolated temp environment before migrations, not over live volumes.
3. Inspect Tailscale/Pi-hole/Caddy resolver path with Luke and companion runbook; audit auth/device expiry and route access, test public DNS while private home.arpa unavailable. Review power recovery/manual BIOS action, boot/start policies, uptime monitoring; use maintenance window with independent SSH/local console. Do not alter networking or reboot remotely without recovery plan/approval. Fix known bad DNS/reachability early when verified. Don't build public fallback yet.
4. Record current voice latency/cold-start missing first word, capture app route and notification behavior on actual iPhone if available. Inspect why GitHub Actions fails and whether source/live policy diverged. Write prioritized issues with dependency/acceptance; identify code that survives vs restructure. Create build status ledger, data owner map, safety manifest and initial ADR; add concise AGENTS guidance (companion).
5. Essential safeguards only: local smoke test, migration backup, repeatable run/test commands, blocked critical deploy check. No comprehensive CI build-out while foundations churn.

**Tests:** baseline unit/integration results; read-only app/host checks; compare registry visible tools to source; test restore to isolated instance; record known issues and reproducible commands; confirm manual recovery.  
**Exit:** Luke can restore/access host independently; actual code/runtime differences enumerated; approved plan for what to refactor vs preserve; no unexplained baseline failures hidden. If runtime access unavailable, label unverified and do not claim deployed state.

### Phase 1 — Foundational contracts, isolation and migrations

**Depends:** Phase 0. **Goal:** settle boundaries before building features.
- Establish shared typed models/error envelope/auth scopes, capability registry validation, provider abstraction skeleton, job/interaction/status API and event signal format. Keep gateway/engine separation and existing worker+runner; define config ownership and safe API route versioning. Use existing structures when compatible; adjust service layout only with rationale.
- Design actual schema migrations for memories/categories, projections, automation records, generic events/outbox/interaction, goal/activity/task/commitment/places contracts; defer physical creation of later tables if their migration can build on stable interfaces. Identify cross-process ownership/transaction strategy. Migrate legacy files/DBs incrementally with dry-run counts, mapping, evidence preservation, backups, no secret exposure; keep compatibility reads and choose one write authority per migration, cut over under controlled version pair.
- Implement shared job registry + status updates/snapshots and audit; coordinate foreground and background scopes, cancellation/retry. Align effective runner classifications with trusted policy; deployment may only occur with required approval, ensure engine/gateway compatible pair release. Add health/version/capability readiness endpoint without secrets. Preserve working voice/basic apps.
- Add thin APIs and mocked providers/app adapters for isolated tests. Document known API names and data contracts, how clients discover capabilities. Set up configuration and task priorities, no code-owned config editing by model.

**Automated tests:** scope denial on read/write and delegation, approval binding/expiry/replay, known/unknown result, concurrency and idempotency, migration twice + old data count/evidence equality, revision conflicts, simulated crash and reconnect, job SSE replay and cancellation, no secret in logging, compatibility and rollback.  
**User acceptance:** disconnect/reconnect a basic session, see active job/status with no fake completion; authorized light/read still works.  
**Exit:** stable audited contracts + schema/recovery plan; source/runtime manifest agrees or documented blocked rollout; no duplicate data owners or unsafe deployment.

### Phase 2 — Tool availability, unified home and central notification delivery

**Depends:** 1. **Goal:** fix obvious known misses and establish one delivery path before sophisticated planning.
- Deploy compatible versions with approval so three reminder tools (or replacement equivalents) actually appear and work. Reuse or migrate `change_automation`, `change_reminder`, `record_reminder_plan`. Verify tool schema registry matches dispatch and runtime. Ensure basic deliberate reads and safe edits work. Inventory finance/homework/calendar/gym/guitar API mismatches; add core supported CRUD, read and app-local categorization/budget tools with policy, reproduce/fix investments page. Defer complex goal logic to Phase 5, no unnecessary Theology/Learning Grove work.
- Caddy unified NOVA Home origin at the existing root, /homework, /finance, /gym, /guitar, /theology, /learning paths using actual existing routes. Reuse home launcher, ensure base-path assets/router service worker/auth scopes. Migrate Gym, correct homework subscription, preserve old links as needed. Test no cross-app scope leakage.
- Route every app reminder through shared outbox and Notify adapter; find/remove or reroute direct submitters. Implement global DND, freshness and manual toggle, relevance/expiry/duplicate collapse, per-device routing and deep links. Add interaction reference and quick response contract (initial UI can be web).
- Add telemetry tool backed by shared existing TV collector or common replacement. Verify wake routine tool integration if existing schedule API ready; otherwise Phase 5.
- Keep homework deterministic configured check times; test with fake clock, cancel completed assignments. Do not send real spam.

**Automated:** app adapter contract CRUD with fixtures, finance no money-moving tools/approval, route smoke and cookie scope, notification gate/release/relevance/dedupe, simultaneous submit, destination deep-link validation, provider rejection vs accepted/unknown, expiry, high attention cannot bypass DND, telemetry parity.  
**Real-world:** one installed NOVA iOS web app receives test homework and gym pushes, opens correct subpage; DND on before send (nothing shown anywhere), off sends still-relevant once; mark test assignment completed cancels remaining. Speak create and cancel gym-day rule, dated reminder, declared plan; verify DB and actual tool return. Verify adding/editing test assignment, app-local test transaction/category and permitted calendar edits. Ask NOVA CPU/RAM/storage and compare TV.  
**Exit:** no remaining registered-but-unreachable essential tool; all device delivery route verifications logged; correct investment page regression test; if a domain lacks endpoint, actual adapter gap issue rather than false success.

### Phase 3 — Memory, session continuity, model routing and basic text chat

**Depends:** 1 (and compatible Phase 2 runtime). **Goal:** personal context without slowing conversation.
- Implement schema/projection/extraction/categorization and migration, FTS5 exact search, intentional retrieval API with evidence/time; session summaries and tail, concurrency-safe post-session jobs. Support AI create/split/merge/reclassify, correction and privacy deletion. Inspect actual skipped pass policy; ensure light actions don't waste expensive calls.
- Build provider-agnostic shared context assembly and text endpoint/UI streaming, explicit switch voice/text with durable thread. Improve voice startup (bounded first-word capture/replay, animation coupling, timing). Job update to active session and reconnect. Expose usage estimates, current model config, bounded Luna default/stronger escalation.
- Add one-time ChatGPT export importer with checkpointing; test sanitized fixture first; Luke supplies real export only when ready and authorizes processing. Compare sample extracted facts and prior changes.
- Prototype low-priority local embeddings/hybrid ranking AFTER baseline works. Benchmark across cold/warm, ordinary load and concurrent agent jobs. Keep auto retrieval optional and degrade gracefully, no hardware buy prerequisite.

**Automated:** extraction/evidence/duplicate/correction/version tests, category changes preserve links, import twice/resume from partial, bad export and prompt injection, concurrent profile merges, thread/summary retrieval on two-second reconnect, permission-bound context, provider/tool error, first audio frame order and cancel, duplicate injection, golden retrieval prompts (exact names and semantic associations).  
**Live scenario:** ask resume/project accomplishments (drone swarm, VR/software projects where seeded); ask broad “I want to build something this weekend” and check relevant memories without explicitly requesting them; ask about unrelated topic to ensure no irrelevant dump; change a fact and later reference both past/current. Demonstrate quick reconnect during memory processing, speak/text switch; verify background completion surfaces automatically appropriately. Repeated cold starts with actual first-word phrase, responsiveness and cost.  
**Measurements:** p50/p95 time to speech/first result, embedding time and CPU/RAM impact, task queue delays, token/usage, user-rated relevant recalled facts and wrong/stale associations; compare profile-only + deliberate search against hybrid. Prefer usefulness and no latency harm.  
**Exit:** core memory/continuity/text works and preserves histories; automatic retrieval enabled only if measured satisfactory (otherwise off with rationale); importer ready and fixture-verified, real import marked pending until supplied/reviewed.

### Phase 4 — General event engine, automations and interaction lifecycle

**Depends:** 1–3. **Goal:** replace specialized reminder-only planner limits with generic time/condition reasoning and deterministic handlers.
- Migrate existing automations and scheduled events/outbox without double scheduling. Define job trigger registration, event lifecycle and typed handler registry, conditional signals, immediate/future child events, cancellation/reconciliation and run budget. Keep deterministic homework on same execution model. Allow multiple occurrences/day, one-offs and arbitrary future events. Implement automation and both queue CRUD tools plus UI inspection, runtime config changes and status.
- Add first-class interaction and event-aware launch; voice/text opens same thread, yes/no/voice card with auth. Add linked follow-up policy scheduler when notification submitted, live completion clears post-pass backup, in-progress defer and expiry. Support definite vs tentative recurring instance overrides.
- Implement weekly/morning/evening generic reasoning templates with injected fake calendar/goals/timeline dependencies for now; no fake live data. Enable morning/evening full flows at Phase 6 once goals/activity are usable, geofence wait only with Phase 9 location. Record no-op decision. Preserve existing configured settings, avoid activating real reminders by examples.
- Ensure deterministic code can handle due condition, DND release and immediate notification action without extra LLM. Reassess event after calendar/plan edits.
- Make scheduling intent explicit. Relative delays use elapsed time on the server. One-offs with an explicit time zone and calendar or homework deadlines retain their source time. A recurring rule can follow the user's current local clock or stay anchored to a named IANA time zone. Show the resolved local time and zone when confirming. Use the home zone as a fallback when the current zone is unknown and say which zone was used. Ask when the intended zone would change a consequential deadline. On travel, recalculate only future occurrences that follow the user. Keep occurrence IDs stable to prevent duplicate reminders.
- Add a manual current-zone setting and tests for Central to Eastern travel and back, a pending alert during a switch, stale and repeated reports, midnight crossings, and DST gaps and repeated hours.

**Automated test with simulated clock/provider:** event claims concurrent workers, crash after commit, replay signal, time-zone/DST recurrence, multiple spiritual occurrences, past due expiry, model invalid output/retry, child event loop budget, cancel while running, manual override persists, DND race, notification-submit linked follow-up once, open vs complete, active/refused/deferred lifecycle, follow-up canceled during session and post-session reconciling.  
**User:** “remind me every two months to call X”; create one-off and edit/cancel; “gym-day bring item” plus change gym plan; weekly Saturday invite move definitely to Sunday 10 (no Saturday reasoning/future week's rule untouched) vs “ask me Sunday” (reasoning event). Invite opens text/voice, switch mid-conversation, complete and no later nudge. Use shortened test interval, not three-hour wait; actual DND test.  
**Exit:** both queues editable and readable from actual voice/text, jobs survive restart, generic future reasoning demonstrably runs an LLM only at event time, no duplicate notifications.

### Phase 5 — Shared goals/habits/activity, tasks/reminders and calendar

**Depends:** 2, 4. **Goal:** all planning inputs reliable and authoritatively linked.
- Build central models/CRUD/progress/paused goals/versioning, Goals & Habits UI; activity recording, dedup/source reconciliation and confidence distinction. Migrate only explicit existing goals with source mappings; let gym app emit or adapter import normalized completions. Permit voice statements of completion and retrospective corrections. Preserve apps' data and switch any old goal writes to NOVA API. Add personal tasks/backlog/durations/deadlines/today view and Reminders UI with full CRUD/recurrence/snooze, integrate homework read without copy.
- Complete calendar write/sync adapter, UID/instance metadata, flexible authorization, plan and activity history distinct. Hook external calendar edits to events; recurring course cancellation and wake routine read/write override; no unrequested real change.
- Implement scheduling utilities for free intervals, fixed/flexible, duration, priorities, estimated travel/prep (stub/user-stated values before map integration), dependencies and no-overlap. Let LLM use tools to assess tradeoffs, return options and ask, not hardwired life choice. Build daily/weekly progress and actual timeline view. Add context retrieval across tasks/goals/activities and app domain states.

**Automated:** every metric, boundaries/timezone/paused period, old target preserved, recurring rules, gym app/session vs conversation dedup, inferred vs verified, edits/correction, task completion stops reminders, homework remaining authoritative, calendar recurrence instance edit/change/cancel reconciliation and conflict, no overlaps and auth, app-local home routine test.  
**User:** track daily yes/no habit, four-times/week target, timed activity, page count and milestone; change target next week and pause travel; record gym from app then confirm verbally (one count); add “things to do today,” estimate, find time, move unfinished to tomorrow; plan gym and edit externally in Calendar (checks update). Ask whether to choose holy hour vs gym: exact neutral refusal of choice plus facts; ask for technical architecture advice—normal recommendation.  
**Exit:** same goal progress in apps and NOVA, task list persists/live tool operations, calendar bidirectional updates tested in safe calendar, actual activity clearly separate from plan.

### Phase 6 — Proactive planning MVP and generative visuals

**Depends:** 3–5. **Goal:** useful day planning without GPS dependency; natural multi-modal teaching.
- Implement three actual recurring reasoning passes using live authorized sources; user-configurable schedules, no-op logic as section 5.3, weekly flexible invitation/linked nudge, morning Focus release, evening review from activity/time history. If no location yet, evening use known/unknown with non-GPS fallback; do not treat inability to geofence as proof. Conditional standing rules share same reasoning and triggers. Evaluate manual time override, task goal balance and plan changes.
- Implement shared visualization renderer, stable artifact/revision API and asynchronous jobs; component library plus genuinely custom generated code in isolation. Wire voice and text, multiple visuals/progressive validated chunks, cancel/revise, no privilege to custom output. Tune stronger escalation based on actual quality. Do not rely on simple static components alone.
- Build a simulation/demo harness for time interventions and memory examples, with synthetic date/location/privacy-safe fixtures. Compare model decisions for ambiguity; evaluate factual correctness, user autonomy, usefulness and cost.

**Automated:** morning planned/on-track => LLM returns silent, at-risk => appropriate invite; weekly busy/trip and override; evening large unknown vs clear; deterministic homework unrelated; mixed conditional automation, completed habit suppresses reminders; no forced personal choice, no action permission escalation; renderer sandbox/CSP and artifact revision tests; progress and responsiveness.  
**User:** run real or dry-run morning and evening check, change target/plan and verify response; simulate Saturday fully occupied vs free, move to Sunday; later ask “what did I do today?” with sources and unknowns. Use voice for a custom diagram of NOVA architecture, ask to move a component, talk while another visual builds, verify exact requested change and no generic template ceiling. Switch to text to finish same planning interaction.  
**Exit:** real planning flow fits Luke's intent and invitations are neither compulsory nor spammy; no location claims before evidence; custom visuals accepted by Luke; core data/queue contracts now sufficiently stable to build full CI.

### Phase 7 — Comprehensive CI/CD, repo hygiene and recovery gates

**Depends:** major structural work through 6 (adjust if audit shows boundaries stabilize earlier; not before foundational architecture). **Goal:** make polished software engineering practices standard for incremental changes.
- Reconcile GitHub Actions failures, self-hosted runner privileges, clean checkout and changed stack detection. Maintain explicit dependency manifest (app → shared libs, contracts, infra, core); compute affected set from correct base/head diff, including renamed/deleted files, shared and dependency changes and unknown paths fallback to broad checks. Avoid untrusted PR code on privileged production runner; separate CI from trusted deployment and isolate secrets. Start with fast scoped lint/format/type checks/unit frontend/backend tests, integration/contract tests, and broader end-to-end for shared/core changes. Deterministic mocks/synthetic data for standard CI; limited real provider tests gated separately.
- Build versioned Docker images only affected services, record commit/image digest/schema version; test image boot/health. Main-branch deploy only verified compatible images, serialized/concurrency-safe; validate migrations; use allowlisted runner and critical protected operations explicit approval. Pair gateway/engine shared revisions or verify rolling compatibility. Don't silently auto-deploy protected runtime or self-modify worker/runner. Routine app-only changes don't restart unrelated apps, but dependency graph explicitly handles shared changes. Health/smoke postdeploy with rollback to known digest and compatible DB backup/forward fix; destructive migration not auto rollback without review.
- Repo issue templates, PR checklist, meaningful changelog, architecture/ADR/API docs, setup/run/test commands, configuration reference, migration/runbooks, dependency/security scans and backup restore drill. Use status matrix and branch protection where appropriate; avoid arbitrary coverage % gates until measured (test behavior, not vanity). Measure CI runtime; cache dependencies/artifacts safely, parallelize appropriate tests, avoid overloading A10 production host. No full pipeline on each app-only edit when unnecessary.

**Acceptance:** mock Guitar-only vs core/contract vs removed/unknown path changes show correct test/build/deploy set; deliberately failed lint/test/build prevents deployment; incompatible migration blocks release; simulate failed health and rollback in staging/disposable env; verify unaffected app/gateway stays running; protected change prompts before disruption, manifest shows live revisions. Test backup restore and SSH/Portainer/manual recovery.  
**Exit:** actual GitHub Actions invocation succeeds and selective deployment evidence exists; verified rollback and runtime protection; further phases use gates instead of bypassing pipeline. Runtime permission exceptions handled explicitly.

### Phase 8 — Native iPhone shell and native features

**Depends:** 3, 4, 6, 7. **Goal:** reusable React app with native privileges; no full UI rewrite.
- Confirm Apple Developer enrollment, signing/dev device; prototype hybrid with real home/domain navigation, trusted auth/TLS and secure token storage. Keep web version and scopes. Add push transport and device enrollment/revocation, notification action/deep links and Focus/Shortcut DND sync; migrate web push only after native equivalent works. Add native bridge constraints and appropriate permission prompts.
- Verify microphone and audio route/foreground interruptions, voice reconnection, animation freeze with profiling; move only necessary code native. Gym Live Activity widget extension, session updates and stop/reconcile. Implement basic location-permission status and on-device cache interface ready for next phase, but defer live automatic GPS logic until tested.
- Close the active text session when the user swipes home or backgrounds the native app. Keep the saved thread available on return. Keep an active voice session connected through normal backgrounding, app switching and screen lock until the user taps End. Test interruption and recovery separately on a physical iPhone. If iOS terminates the process or the connection is lost, show the actual voice state and preserve the thread for an explicit reconnect.

**Automated:** native bridge API contracts, navigation and deep-link invalid IDs, offline credentials/revocation, APNs delivery adapter mock, app state and workout timer transitions, no duplicate delivery.  
**Physical iPhone:** install signed build; single app all subpages, switch voice/text and receive valid homework/gym/task/weekly pushes, DND gates, quick-action responses, deep link from locked/cold state, animation smooth while connecting; Gym workout lock screen Live Activity starts/updates/ends and stale/restart handling visibly correct. Keep web app usable and document lifecycle/permission limitations.  
**Exit:** actual iPhone works, not just emulator; no duplicate notifications; native prerequisites confirmed or clearly blocked by signing/device/setup. Do not proceed pretending location is native-ready if not.

### Phase 9 — Location, Places, maps and travel field testing

**Depends:** 5, 8. **Goal:** reliable approximate location and time budget, not perfect tracking.
- Implement adaptive native collection, offline durable buffer and scoped ingestion, timestamp/accuracy/order/dwell/hysteresis, raw+visits+Places model, manual controls and history UI. Teach important locations with Luke; keep unlabeled stops. Document privacy/export/delete and backups. Connect status and meaningful geofence event to engine. Test multiple home contexts; no assumptions on campus vs Massachusetts.
- Verify actual Apple Maps client/server API; implement provider adapter, alias resolution/ambiguities, travel ETA and multi-stop chain available to reasoning when phone not foreground where feasible. Offline/no route fallback with uncertainty. Optional native Maps handoff not a blocker.
- Feed a fresh IANA time zone from the selected iPhone into the Phase 4 scheduling policy, with timestamps, stale-report handling and a manual override. Check departure and return trips between home contexts on the phone. A time zone report needs no GPS coordinates.
- Implement deterministic departure trigger with AI-approved event metadata, travel and movement checks, dependency recalculation, notification card and rescheduled checks. Evening conditional geofence and other automations; avoid repeated LLM on jitter. Collect baseline battery and resource use. Feature flag for proactive nudges until accuracy acceptable.

**Simulation:** stationary home, walking toward class, far/stationary/off track, class next-door vicinity, gym late with/without next commitment, lunch overrun, stale/no permission, out-of-order offline batches, repeated region enter exit, timezone and home context switches; visit dedup, expiry, single-fire signal, route provider unavailable, no location-based decision for optional event.  
**Field test (multi-day):** walk dorm→campus/class→gym, stay stationary, drive/event away→home, cross noisy neighboring building, network off then sync, location permission changes, compare timestamp/accuracy and estimated departure with actual user observation. Use sample data, not precise building success assumption. Measure false nudges/missed useful nudges, region events delayed/missing, battery impact vs similar day/location disabled and phone/backend data volume; tune thresholds with Luke. Check no compass/ETA false certainty, no notification while already plausibly en route; quick yes/no/voice works. Test map plan incl multi-stop Starbucks and saved personal alias, travel-aware calendar; verify geofence night invite only once when required and still relevant.  
**Exit:** actual useful broad-awareness trials accepted; no critical assumption of exact background timing; if OS limits prevent fresh polling, document adaptation and degrade to last-known/explicit check rather than repeatedly wake device. GPS automation remains opt-in and independently disableable.

### Phase 10 — Integrated adaptive planner, daily-use trial and gap audit

**Depends:** 6, 9. **Goal:** finish core vision rather than isolated demos.
- Connect real visits/activity, route and motion evidence into reasoning passes; combine current calendar/tasks/goals, standing automations, location and user memory, proactive but not forceful. Implement full evening unknown activity question/known Place learning and dependent schedule recalculation. Respect all consent, recurrences, priorities and confirmed decisions. Prevent stale calendar/GPS and absent logs from implying user behavior. Capture actual reasoning outcomes and notification effectiveness (not inferred dismissal).
- Re-evaluate audit matrix and V1 carry-forward behaviors with user. Verify all configured rules including multiple spiritual reminders if explicitly enabled, DND, history import, tools, scope, backup/recovery; check old app standalone push eliminated, effective runtime registry, stable routes, telemetry single source, model budgets and resource performance. Remove compatibility writes only after verified migration and retention/export; preserve raw evidence.
- Daily-use trial for at least a representative week where practicable: use genuine voice/text plans with opt-in tracking and normal school/break simulation, mark confusing behavior, test after missed plan, spontaneous free time and unknown place. Luke adjusts style/automation settings, not code for each example. Report based on observations and explicit criteria, not just happy path. Tune templates, model effort and UI in response to feedback. Review UX with user before finalizing defaults.

**Acceptance scenario set:** see Appendix A; all relevant automated gates pass plus physical testing cases; no lost first words or unresolved false-completion behavior; meaningful proactivity and agency supported. Record measured end-to-end latency vs baseline, resource usage, estimated spend; note unverified edge cases.  
**Exit:** user accepts core NOVA daily workflow; critical defects fixed, outstanding optional items tracked and no false claim that deferred things are done.

### Phase 11 — Optional remote fallback and maintenance

**Depends:** stable core, explicit approval for public exposure. **Goal:** improve access if private VPN unavailable; not needed for core.
- Audit existing guest-only Tailscale Funnel; keep guest isolated, never extend it to personal APIs casually. Choose independent authenticated HTTPS reverse tunnel (e.g. Cloudflare Tunnel if account/domain available and terms fit), restricted to intended NOVA surface, same auth/device scope and audit, rate limiting, TLS and least privilege. Do not expose NAS, databases, Docker, worker/admin endpoints, SSH or unrelated services by default. Optional developer access is a separate explicit policy, not blanket tunnel exposure. Client private-first and authenticated fallback failover with safe write retries, preserve thread/job state. Test Tailscale off, ordinary public browsing/captive portal, text and scoped APIs; no promise flight network allows voice/VPN. No mandatory second-device approval just to use fallback, but preserve actual enrollment/auth requirements.
- Rehearse power/DNS failure, Docker/service restart and backups; use shared telemetry and monitoring, report status and repair opportunities. Do not introduce autonomous arbitrary code repair. Optional Maps navigation handoff, CarPlay and automatic sleep tracking remain separately approved experiments, no blocking dependencies.

**Exit:** optional fallback validated if chosen, with security review and unrelated service isolation; otherwise deferred clear issue. Core can be finished even if optional work omitted.

## Appendix A — Cross-system real-world acceptance matrix

Use fixture accounts/test calendar/habits where possible; don't modify actual finance records or deploy live critical containers without approval. Each scenario needs observed outcome plus associated event/job/audit IDs; compare timestamps, logs and UI. For simulated paths record that physical behavior not verified.

| ID | User scenario | Required observed behavior | Phase |
|---|---|---|---|
| A01 | Cold-start voice, speak immediately | First words preserved; UI doesn't freeze; no unsolicited mic, clean end | 3/8 |
| A02 | Disconnect and reconnect 2 sec later | Last turns available, previous summary/job status accurate, useful completion without asking | 3 |
| A03 | “Help with my résumé” then “I want to build something” | Specific relevant historical projects and broad interests where evidence exists; no stale/imagined details | 3 |
| A04 | Import/export and correction | Resume interrupted import, duplicate source not duplicated, editable correction and full evidence | 3 |
| A05 | Use NOVA Home iPhone for homework/gym | Actual device notification via unified app, correct paths and no duplicates, DND holds all | 2/8 |
| A06 | Gym-day instruction, later plan change | Saves natural-language standing rule, multiple conditional actions, cancel/recompute concrete events | 4/6 |
| A07 | “Remind me to call X every two months” | Recurrence, view/edit/snooze/cancel via both modes, survives restart | 4 |
| A08 | Weekly review tomorrow definitely vs tentatively | Concrete notification vs future reasoning, one occurrence only, correct next week | 4 |
| A09 | Review invitation unanswered, then text/voice completes | 3h policy (accelerated fixture), recheck availability, active defer, cancel follow-up on completion, no assumption from dismiss | 4/6 |
| A10 | Goal four gym visits tracked from app+voice, pause/change target | Accurate dedup and historical scoring; pause not failure, source confidence | 5 |
| A11 | To-do today, homework deadline, time estimate, move to tomorrow | One list projection, clean task state/reminders, realistic time and no competing priorities decided | 5 |
| A12 | Class canceled or event moved outside NOVA | External edit updates occurrence-specific metadata/checks and requested lights/TV schedule change | 5 |
| A13 | Morning all on track vs risk | LLM evaluates either way, silent on track; invite only if needed, DND release + relevance | 6 |
| A14 | Evening clear vs substantial unknown time | LLM evaluates, quiet if sufficient, ask meaningful gaps only, away→home conditional once | 6/9 |
| A15 | Personal choice about spirituality/friends/gym vs technical choice | Neutral inability phrasing plus evidence for life choice, normal technical advice; explicit routine allowed | 5/10 |
| A16 | Teach with novel architecture visualization while talking | Async custom generation, progressive visible output, spoken revision, isolation and responsive voice | 6 |
| A17 | App-only commit, core change, failing deploy | Affected set, CI and image validation correct; live safeguards, rollback | 7 |
| A18 | Gym Live Activity and native permissions | Actual lock-screen session state, pause/end and interruption handling | 8 |
| A19 | Dorm 15min before class vs already en route | Effective latest departure, no unnecessary nudge if plausibly on track; Yes/No/Voice, evidence not certainty | 9 |
| A20 | Lunch runs over, gym followed by fixed event | Recalculate feasible window/travel; offer shorten/move/decline choice, no automatic value decision | 9 |
| A21 | Location offline/jitter and repeated unknown stop | Offline sync once, timestamps/freshness, no chatter; ask label only when useful, real confirmed place | 9 |
| A22 | Multi-stop outing with personal alias | Map resolves public business + known personal place, travel and dwell estimates, uncertainty stated | 9 |
| A23 | CPU/storage question while another agent busy | Shared telemetry on TV and NOVA, optional auto-retrieval throttled; voice remains responsive | 2/3/10 |
| A24 | Tool/job fails, scheduler reboot, model limit | Honest status, durable retry/reconciliation/relevance, deterministic work continues, no duplicate actions | all |
| A25 | Fallback (if built) Tailscale off | Authenticated text and scopes working independently, no guests/unauthorized access | 11 |

## Appendix B — Execution ledger and phase handoff template

For each phase, Codex must create/update existing project documentation with the following (adapt filenames to conventions):

```
Phase / issue IDs:
Target requirements / explicit non-goals:
Current source and deployed versions:
Architecture decisions, alternatives and rationale:
Files/services/data owners changed:
Migration plan + before/after counts + rollback:
Actual commands and automated test results (baseline vs introduced):
Security/permission impact:
Performance metrics (where applicable, p50/p95 and test conditions):
Real device/user acceptance procedure and observed outcomes:
Known gaps, unresolved decisions, blocked verification:
Deployment approval and outcome / rollback:
Next phase prerequisites / status:
```

Maintain a requirements traceability matrix mapping section/acceptance ID to issue, implementation files, CI tests, deploy revision and human acceptance. At phase start Codex should consult actual repo and ask only questions that matter. At phase end show Luke important design/behavior changes, actual evidence, outstanding work, and explicit stop/go. Do not redefine a requirement downward to satisfy a test, substitute deterministic fake logic for agreed LLM reasoning, replace custom visualization with templates only, or mark a feature complete merely because its source compiles.

## Appendix C — Later NOVA Coding pass: charter (not authorized as core implementation)

Luke's vision is a voice-first engineering workspace, not ordinary “vibe coding” and not a full custom IDE. The assistant should teach system design while a competent coding agent implements. Detailed provider/IDE/agent integration, project storage, security and UX decisions are for a separate design conversation. Capture the following so V2 foundations don't need another rewrite:

- Conversational architect/design mode: discuss requirements, unknown alternatives, why one backend/storage/network approach fits, tradeoffs and risks; ask Luke to choose important architecture choices. Turn long conversation into detailed versioned spec/Markdown roadmap and tests; preserve decisions and outstanding questions. Switch explicitly from design to implementation; never start repo changes merely because discussion began. Technical recommendations allowed, personal decisions boundary unchanged.
- Coding worker integration: NOVA voice/text interface orchestrates a capable Codex/Cursor worker, prepares richer prompts from approved design, routes meaningful approvals/questions back promptly (spoken while active, text/notification otherwise), reports progress and results; implement and teach concurrently without unnecessary blocking. Preserve existing durable async job contract, user-approved change prompts, restricted operations and manual recovery. Read-only analysis/teaching can occur while worker writes a worktree; explain from observed stable completed changes, not an inconsistent or imagined file. Protect runtime-impacting NOVA self-changes and critical restarts; no unrestricted self-healing.
- Visual engineering: mutable architecture diagrams always for projects, planned-vs-actual view, live frontend preview when applicable, explain code/data flow by selecting files/functions, walkthrough logs/tests/debugging, highlight material changes and milestones, show options with diagrams updated by speech. Reuse the V2 artifact rendering and job-status interfaces, not build duplicate renderer. Optional learning checks; teaching while agent runs is goal, not a compulsory quiz before routine work.
- Project workspace: retain repo, branch/worktree, plans, decisions, session/job state, usage, issues, milestones, artifacts and progress; resume later. Support projects on either homelab or Mac with scoped enrolled local runner for hardware-dependent work and safe authenticated command contract. Avoid broad remote shell access, credential sharing or unreviewed execution; exact worker/agent SDK and auth methods TBD after evaluating supported options.
- GitHub control: ability to create repo, issues, PRs, update project boards, tasks, actions/CI, docs/releases via authenticated supported GitHub API/CLI or suitable tool, without manual browser every time; least privileges, explicit approvals for sensitive remote writes/merge/deploy, never fabricate permissions. Aim for tidy professional repositories and reusable project conventions, CI/build/test hygiene, docs and issue status (not duplicate NOVA's personal task tracker). Usage/cost view and controls.
- Build separate plan after core acceptance. Likely start with authenticated worker orchestration and approval/status bridge, then project/spec mode, visual file/preview and repo integrations, then laptop worker, then bounded self-healing/ops with diagnostics and rollback. Do not choose providers, giant IDE or autonomous repair policy until that pass. V2 should leave clean shared interfaces, not implement half of these features prematurely.

---

**Handoff note:** This specification is grounded in the original V1 master design, December audit and Luke's more recent decisions. Schema/endpoint names, scoring heuristics, work ordering within a phase, exact model versions and thresholds are engineering proposals to validate against the actual repo and devices. Explicit V2 behavior and user agency rules are requirements. No code or live infrastructure was changed in preparing it.
