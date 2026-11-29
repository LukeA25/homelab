# GYM_MASTER_DESIGN

**Version:** 1.0 — 2026-11-27  
**Purpose:** Build specification for the personal gym application in the homelab.  
**Companion:** `apps/gym-app/TRAINING_PRINCIPLES.md` (scientific evidence, training philosophy, prescription defaults, progression/recovery rules, and references).  
**Status:** Functional design agreed in conversation; technical choices and interface details marked below are proposed implementation defaults, not claims about the existing repository.

## 0. Instructions to the implementation agent

Read this document and `apps/gym-app/TRAINING_PRINCIPLES.md` together before making changes. This file describes what the app does, its user experience, data contracts and integration behavior; the companion describes how training decisions are made. Do not copy scientific constants into multiple places. Use a versioned `training_rules.yaml` or equivalent configuration aligned with the companion. Do not silently replace agreed user preferences with generic advice.

First inspect the existing homelab repository, deployment configuration, authentication, notification service, NOVA gateway and comparable apps (especially the finance app's chat/proposal pattern). Reuse existing conventions where practical. The proposed endpoint names, tables, framework and folder names here are semantic contracts, not an instruction to break existing conventions. Do not modify unrelated services or assume their interfaces exist. Record discoveries and any deviations before implementation. Preserve existing data and provide migrations, backups and rollback. Implement in testable stages, not as a single unreviewable rewrite.

Labels used here:
- **REQUIRED:** user-confirmed feature or explicit behavior.
- **PROPOSED DEFAULT:** reasonable implementation decision, changeable after review; not explicitly chosen by the user.
- **OPTIONAL/LATER:** not required for the initial build.

If documents conflict, explicit user decisions and safety constraints take precedence; use this file for application behavior and the companion for scientific logic. Record unresolved conflicts rather than guessing silently.

## 1. Product vision and scope

Build an adaptive, phone-first resistance-training app, not merely a logbook or generic AI chatbot. The workout experience must continue naturally from previous sessions. The user should know what to lift, what they lifted last time, what remains to be trained, and how best to use the time available. Plans should reflect actual behavior rather than an idealized routine that is consistently unfinished.

### 1.1 Confirmed requirements

- All active workout interaction is through the phone; no voice logging or watch workflow is required. NOVA remains useful outside workouts for accountability and discussion of reports.
- Track individual sets, actual weights, reps, and rest; previous comparable performance is visible during lifting. Optional RIR and fatigue data should never slow down ordinary logging.
- Start, pause, resume and finish sessions. Pausing **never extends the wall-clock workout deadline**.
- Adapt plans to a varying number of available training days, a limited session duration, and interruptions, equipment availability or fatigue.
- Identify undertrained muscle groups using actual completed direct and indirect work, show their significance and suggest useful remedies.
- Enforce the user's direct-muscle 48-hour scheduling preference. Indirect work alone does not activate the restriction. Details are in the companion.
- Learn from historical completion, timing and performance, including frequent early departures and squat-related fatigue.
- Provide estimated 1RM calculator and historical tracking for bench and squat; enable other suitable exercises optionally.
- Include bodyweight logging and trends, with no assumed weight target.
- Provide an embedded, tool-enabled AI coach, automatic weekly analysis and conditional live-session assistance; do not run an LLM continuously.
- Generate the weekly review in advance of Sunday 10:00 AM local time and use the existing NOVA notification system to deliver it at that time. NOVA should be able to discuss it with the user.
- Use evidence-based guidance with concise recommendations and expandable explanations/citations.

### 1.2 User context (cold-start inputs, not measured facts)

The user usually aims for four workouts per week, with 45–60 minutes per visit. Existing routines often prescribe six exercises with three or four sets, but actual sessions typically contain about four exercises and two or three sets. Leg days often contain only three exercises because back squats are draining. The former accessory day was rarely completed. The user occasionally needs to leave early, may talk to someone or take a bathroom break during a workout, and prefers longer rests when useful. The app must not treat an incomplete template as a failed session.

Training objectives and preferences (strength first, shoulder growth secondary, moderately balanced physique, barbells/machines, optional RIR, supersets, adaptable routines, etc.) are authoritative in the companion. Expose them through editable settings rather than baking them into application code. Do not infer an injury, current lifting weight, fixed gym schedule, or bodyweight from this specification.

### 1.3 Scope exclusions

No voice-first interface, mandatory smartwatch, live continuous AI session, calorie/macro tracker, meal logging, sleep tracker, medical diagnosis, automatic purchase/payment, or social network. Cardio, mobility, photos, Apple Health import, and native iOS Live Activities are possible later features only. Warm-up set support is part of lifting, not a separate mobility program. No mandatory integration with external fitness accounts. No web research on every workout or weekly report.

## 2. Information architecture and navigation

**Required direction:** five bottom tabs, with the active workout as the most prominent interaction. Exact styling, branding, icons, and layout are not yet selected. Use the homelab's existing design language as an initial candidate, not a requirement to reproduce NOVA's TV dashboard.

| Tab | Primary responsibilities |
|---|---|
| Home | Weekly attendance, next workout, weekly availability/plan, duration selection, start/resume, high-value recommendations and report access |
| Train | Session preview, active exercise and set logging, rest clock, session deadline, adjustments, finish summary |
| Body | Front/back muscle map, coverage, recovery eligibility, direct/indirect sets, meaningful gaps, bodyweight entry/access |
| Progress | Exercise history, strength/e1RM graphs, personal records, attendance, bodyweight trends, weekly reports |
| Coach | Chat with the agent, proposed changes and approvals, routine editor, exercise library access, training rationale and preferences |

Routine editor, exercise library, settings and report detail may use nested routes; do not add more permanent bottom tabs unnecessarily. Maintain an always-accessible resume control when a session is active, even on other screens. Phone-first touch targets, accessible labels, readable numbers, dark-mode compatibility, high contrast, and minimal taps. Color must not be the only way to communicate recovery status or warnings. Proposed mobile layout must be reviewed separately; this document does not finalize visual design.

## 3. Main user journey

```mermaid
flowchart TD
    A[Open Home] --> B[Review or adjust weekly availability]
    B --> C[Choose today and available minutes]
    C --> D[Preview feasible session]
    D --> E[Start workout]
    E --> F[Log set: weight and reps]
    F --> G[Automatic rest stopwatch and target]
    G --> H{Remaining plan still fits?}
    H -->|Yes| F
    H -->|No| I[Deterministic replan; AI only if needed]
    I --> F
    H -->|Finish or no remaining work| J[Review and save session]
    J --> K[Update history, goals, coverage and learned profile]
    K --> L[Weekly review and NOVA notification]
```

### 3.1 Home screen

Show attendance against the weekly target (e.g. 2/4), next proposed session, last completed workout/date, estimate of realistic duration, current weekly plan, notable recent records, and one or two actionable recommendations. Make Start Workout prominent, replaced by Resume if appropriate. Allow a user to choose a routine or accept the generated session. Show when data are too sparse to personalize. No requirement to read a report or complete a questionnaire before lifting.

### 3.2 Weekly planning

- Base routines are editable, persistent templates, not rigid assignments to weekdays.
- A weekly plan is a separate entity with actual dates/availability, planned session types, estimated duration and a rationale. The session is a further independent snapshot.
- Prompt for expected days and available time when useful; permit quick changes at any time. Use optional calendar-derived windows through NOVA if available; user availability overrides inference. Do not create calendar events automatically without permission.
- For fewer available days, generate sensible alternatives (e.g. two sufficiently spaced full-body sessions or complementary sessions if days are adjacent). For four days consider upper/lower or PPL + adaptive day, not just a forced accessory day. Use actual rolling training history from previous weeks; never reset eligibility on Monday.
- Missed or moved sessions trigger review of future sessions; do not shift blindly if overlap occurs. No attendance penalty for honest changes in availability. Display why the next workout is proposed and any constraints preventing an ideal plan.
- Week boundary and goal counting should align with NOVA's weekly review convention after repository inspection. Proposed default: Monday–Sunday local calendar week for attendance, while Sunday morning reports use a clearly labeled trailing seven-day cutoff to avoid pretending Sunday is complete.

### 3.3 Session setup and preview

Quick durations: 30, 45, 60, 75 minutes, custom duration, and unlimited. Default to a sensible 45–60 minute choice or recently used value, not a rigid commitment. Provide an optional quick energy rating (e.g. 1–5 or low/normal/high); default is unknown if omitted. Allow selecting available equipment or marking something unavailable when needed.

Preview should list ordered exercises, sets, target rep range, suggested load if known, recommended rest, estimated exercise/session time, primary goal/muscle coverage, and optional work. Show must-do versus optional work without declaring that completing all sets is required. Provide reorder, add, remove, replace, change sets, and start. A temporary change affects only this session; offer a separate explicit action to save a template change. Do not invent initial weights for unknown exercises; allow the user to enter the actual first load.

### 3.4 Active workout experience

One exercise at a time by default, with access to the entire remaining list. Each exercise view should show:
- Exercise name/variant, exercise progress (e.g. 2 of 4), completed sets, target reps, suggested load and rest.
- Set rows with previous comparable weight × reps, current editable load and reps, completion state, optional RIR, and optional warm-up classification.
- Prepopulate load from appropriate history or the progression recommendation. Make actual reps quick to enter; never record a suggested value as actual without user confirmation. Preserve drafts. Support +/- and numeric keyboard without excessive taps.
- Complete-set button commits the set, timestamps completion, updates coverage and starts the rest timer automatically. Support correction and undo, with recalculated downstream values.
- For bench/squat, show estimated 1RM for qualifying completed sets and session best unobtrusively; a standalone calculator should also be accessible.
- Show prior workout, exercise notes, records and a small history view without leaving the workout or resetting timing.
- Show current rest timer, session elapsed time, remaining time and progress. Provide pause/resume, finish, and an obvious adjustment menu.
- Support a manually selected **Begin next set** action (to stop the rest timer at actual set start) and direct completion if the user skips that action. In the latter case, exact rest is unknown; keep the measured interval between completions as a distinct metric rather than claim it is true rest. Proposed default: make Begin Set a single tap, not a required action for logging.

Controls: add/remove/reorder/skip/substitute exercise; add/remove/skip future set; mark equipment unavailable; change time remaining or total time; optional fatigue; optional notes; pause/resume; request AI help; finish now. For skipping, offer quick optional reason (time, fatigue, equipment, preference, other); never force a reason or infer a specific one. Editing the remaining plan must preserve all completed work. If a partially completed exercise is removed, retain its logged sets in history. Allow manual overrides with clear validation and, where relevant, a warning/explicit confirmation rather than silent bypass.

### 3.5 Pause, duration and clock semantics (critical)

Keep three distinct timing concepts:

1. **Wall-clock session:** `started_at` to current time or finish. This includes rest, conversation, bathroom breaks, backgrounding, and explicit pauses. `deadline_at = started_at + selected_total_duration` for a bounded session. Remaining time is max(0, deadline minus now). A 60-minute session begun at 4:00 PM ends its time budget at 5:00 PM even if paused for 15 minutes. The UI continues showing the clock during a pause.
2. **Unpaused session time:** wall-clock elapsed minus explicit pause intervals. Includes ordinary rests, exercise transitions and lifting; not pure exertion time. Useful for analytics, never used to extend the deadline.
3. **Rest interval:** time from completion of a set to start of the next relevant set, with explicit pause/interruption overlap recorded. Rest goal is advisory; show elapsed and remaining against target, then continue counting elapsed after the target. Do not reset the rest clock just because the recommended time passed. Record supersets/transitions separately as needed.

When paused, preserve the workout state and ongoing elapsed time; prevent accidental completion, show Resume, and allow finish or intentional time adjustment. Resume after a material pause triggers re-evaluation of remaining work. For interrupted rest, store full elapsed rest and mark pause overlap; exclude or separately analyze contaminated observations for learning. At zero time remaining, suggest finish or explicit extension; never automatically discard logs, close the workout, or encourage rushing a heavy lift. An explicit duration change is the only way (besides switching to unlimited) to alter the session deadline. Distinguish "change total duration" from "I have X minutes left"; the latter sets the deadline relative to now. Record adjustments for audit.

Use timestamps, not accumulated frontend timer ticks. Backgrounding, phone lock, network loss, page reload or device sleep must not alter the deadline. Use UTC timestamps in storage and configured local timezone for display/scheduling. Handle clock changes and sync conflicts gracefully. Alerts at target rest may use in-app notification/vibration/sound if supported and user-enabled; PWA background/lock-screen delivery is not guaranteed. Do not claim native Live Activities without implementing and testing native support. The workout must remain fully usable without notifications.

### 3.6 Supersets and special exercise logging

Superset groups contain separate exercises with separate set data, ordered into rounds. Show which exercise comes next, and rest after rounds as appropriate under companion rules. Preserve independent muscle mapping and progression history for each exercise. Supersetting must be easy to enable/disable on the fly. Support working versus warm-up sets, optional failed-attempt annotation (not a successful rep), unilateral/side-specific work when applicable, bodyweight and added-weight movements, and machine variants. Clear convention for dumbbell load per hand vs total, barbell total including bar, machine displayed load, and assistance on assisted movements. Never silently merge incompatible weight conventions or machines.

### 3.7 Finishing, early departure and summary

Finish is user-controlled at any time, even while paused. Show summary and allow correcting final entries. Save actual session even if shorter than planned, with original plan and revisions available for later comparison. Empty/accidental sessions may be discarded explicitly; legitimate abbreviated sessions count toward attendance according to companion default. Finishing must be idempotent (double tap/retry does not duplicate workout or goal count).

Summary: wall-clock duration, optional unpaused/paused time, completed vs planned exercises and sets, total repetitions, volume where meaningful (explain limitations across machine/weight conventions), rest statistics, records, e1RM, direct/indirect coverage, weekly attendance, and a few next-session insights. Distinguish skipped work from unlogged/unknown work. Do not treat missing sets as zero-performance sets. Update recovery eligibility from actual completed work, not planned exercises. The next recommendation should use updated history immediately; no LLM call is necessary on normal completion.

## 4. Routine and exercise library

### 4.1 Routine editor

Create, edit, duplicate, archive and reorder named templates. Each contains exercise variants, sets, rep range or special target, optional load increment, rest override, grouping/superset, priority and notes. Template revisions must not change past sessions; snapshots/version IDs are required. Allow multiple variants (PPL, upper/lower, full-body A/B, adaptive sessions). An adaptive day is generated from eligible priorities and recent gaps rather than requiring the old fixed accessory routine. Keep the historical routine for reference and optionally reuse it.

### 4.2 Seed templates from the user's screenshots

Import these as the original editable starting templates, not optimized prescriptions or evidence rules. No historical weights, dates or completed sets were supplied. Do not fabricate them. Exercise library can resolve ambiguous labels during setup; abs has no prescription in the source.

| Push | Original prescription |
|---|---|
| Barbell Bench Press | 3 × 5–7 |
| Incline DB Press | 3 × 8–10 |
| Cable Tricep Pushdowns | 3 × 10–12 |
| Seated Overhead DB Press | 3 × 10–12 |
| Overhead Tricep Extensions | 3 × 10–12 |
| DB Lateral Raises | 3 × 12–15 |

| Pull | Original prescription |
|---|---|
| Weighted Pull Ups | 4 × 6–10 |
| Incline Row | 3 × 8–10 |
| Incline DB Curls | 3 × 10–12 |
| Rear Delt Flys | 3 × 12–15 |
| Cable/Machine Rows | 3 × 10–12 |
| Cable Curls | 3 × 12–15 |

| Legs and Abs | Original prescription |
|---|---|
| Back Squat | 3 × 5–8 |
| RDLs | 3 × 8–10 |
| Calf Raise | 3 × 12–15 |
| Leg Curls | 3 × 12–15 |
| Obliques | 3 × failure |
| Abs | Unspecified |

| Accessory (historical, rarely completed) | Original prescription |
|---|---|
| Curls/Skull crushers superset | 3 × 10–12 |
| Cable Lat Raise (interpreted as lateral raise) | 3 × 15 |
| Incline Hammer Curls | 3 × 12 |
| Face Pulls | 3 × 15–20 |

Original names such as Incline Row, Cable/Machine Rows, Obliques, Abs and Cable Lat Raise need variant clarification before precise mapping/analytics; do not assume equipment details. The old failure target is imported as template metadata, not a rule overriding current guidance.

### 4.3 Exercise data

Search and filter by name/alias, equipment, movement category, primary/secondary muscle, exercise variant, and whether eligible under current constraints. Exercise detail includes descriptions, setup/technique notes, substitutions, default load convention/increment, history, and evidence/rationale when available. Allow creating custom exercises and editing mappings with validation. Seed enough variants to cover the original routines, common barbell/machine alternatives, shoulder work, and time-saving accessory pairings. No requirement for a massive exercise database or video catalog in v1.

Maintain stable canonical exercise IDs and variant IDs. A mapping is versioned and lists direct, meaningful indirect and incidental muscles. Changing a mapping should be auditable and not silently corrupt historical totals; choose a consistent historical recomputation strategy, preserve original mapping version, and label recalculated metrics. Different variants and machine settings are not interchangeable records. Evidence rules and coverage weights come from the companion.

## 5. Adaptive planning and deterministic training engine

The always-available engine handles calculations and ordinary plan changes. It should be fast enough to update after every relevant interaction, even with an unavailable LLM. The engine does not need to call a model for completing sets, rest ticks or changing a weight.

### 5.1 Inputs and outputs

Inputs: preferences/rules version; availability and actual dates; selected session duration/deadline; original template and current plan; completed sets; exercise catalog/variants and equipment; learned timing estimates; rolling muscle coverage/eligibility; goals and exercise progress; optional fatigue; recent skips/interruptions; user locks or overrides.

Output: ordered feasible exercises and remaining sets, rep/load/rest targets, estimates and confidence, priority vs optional classification, rationale for changes, explicitly unmet objectives, and a versioned plan ID. The plan must be a structured object, not a prose response. Unknown timing/load should be marked as such. Include a fallback if no valid candidate exists.

### 5.2 Replanning behavior

Estimate total duration from setup, warm-ups, set work, rest, transitions and optional buffer. Use cold-start assumptions until learned estimates are sufficient. Do not fit a plan by assuming zero transitions or impossibly short rest. When time is lost, preserve completed sets and respect the hard deadline, except if user explicitly extends it. Prefer changing optional/low-priority work before compromising important objectives. The specific prioritization, training prescriptions, 48-hour rule, recovery treatment, supersets and progression rules are defined in `apps/gym-app/TRAINING_PRINCIPLES.md`.

Replan remaining work when meaningful changes happen: time adjustment, resume after pause, exercise/sets skipped, unavailable equipment, fatigue, or a plan estimate exceeding time. Small changes should not churn the entire routine. Show what was removed/added/reordered and why; provide undo or a manual plan alternative. Respect user-pinned exercises when feasible, but flag conflicting constraints. The planner should distinguish what is scheduled, what is complete, and what is still feasible. If no meaningful work fits, recommend finishing rather than filling time with arbitrary exercises.

Example: user starts a 60-minute push session, completes two pressing exercises, and then indicates only ten minutes remain. Engine selects an eligible high-value remaining exercise (e.g. lateral raises if appropriate) and explains the tradeoff. No fixed guarantee about that exercise; actual coverage/time/eligibility decides. On leg day, plan realistically around fewer exercises and fatigue, and redistribute eligible work if necessary rather than demand the six-item template.

### 5.3 Progressive overload interface

Display suggested next load and reason, based on comparable history and versioned companion rules. Allow accepting or overriding it. Store recommended and actual values independently. Provide progression history and hold/increase/reduce rationale. The system must not interpret a skipped set, different equipment, unknown RIR or a short session as evidence of a failed progression. Permanent target/configuration changes require the appropriate approval. No automatic forced increase.

## 6. Body tab: muscle coverage and recovery

**Required direction:** an interactive front/back anatomical muscle map with selectable regions, plus text/list alternatives for accessibility and muscles not easily represented. Exact artwork and palettes are proposed visual work. Show direct and indirect exposure separately and a meaningful coverage summary; avoid a misleading precise physiological readiness percentage. Use a coverage view and recovery view or clear legend rather than one color mixing unrelated measures.

For a selected muscle: last directly trained date/time; last indirect exposure if known; direct sets, indirect sets and estimated equivalent sets in selected rolling window; direct recovery eligibility and earliest next eligible time; relevant sessions/exercises; importance of current gap relative to goals; suggested exercises with explanations. Shoulder heads should be distinguishable (anterior/lateral/rear) where mapping permits; other meaningful groups include chest, lats/upper back, biceps/triceps, quads, hamstrings, glutes, calves, abs/obliques and other mapped groups. Do not imply all need equal isolation or volume.

Coverage views: rolling 7 days, longer trends (e.g. 28/30 days), and current plan versus completed where useful. Recovery clock is based on latest relevant completed direct work, never on week boundaries or template assignment. A muscle inside the user's recovery window should show restricted and time until eligible, not "X% recovered". Indirect-only work is tracked and can be surfaced as a caution but does not by itself block scheduling under the confirmed rule. The same session can contain multiple sets/exercises directly training a muscle; the between-session constraint is not a restriction on sets within that session. Use companion rules for mapping and credit. Explicitly distinguish no recorded data from no training; do not label gaps as certain until history supports them.

## 7. Progress, records and bodyweight

### 7.1 Exercise analytics

Provide an exercise detail with session history, actual set rows, load/repetition trends, volume where comparable, rest/effort, and records. Filters by variant and date range; clear distinctions between real personal records, estimated strength records and prescribed targets. Show relevant historical values in active sessions. Compare consistent movements, loads and units only. Graphs must remain useful with sparse history and handle missing observations, corrections, and unit changes.

### 7.2 Estimated 1RM

Bench press and back squat have this feature enabled by default. Allow a quick standalone calculator taking weight and reps, and automatically compute eligible per-set and session-best estimates after logging. Use the formula, qualifying rep ranges, handling of singles and uncertainty from the companion. Store source set ID and formula version; calculate with unrounded inputs and round only for display. Display a historical line chart with raw points and optional rolling trend; make it clear this is a predicted value, not an actual tested max. A performed single need not be a maximum. No invitation to test unsupervised maxima. Never fabricate RIR or an estimate from a failed rep. Corrections should recompute dependent records. Optional enablement for other suitable lifts is permitted.

### 7.3 Bodyweight

Allow manual date-stamped entry, edit/delete with confirmation, unit preference, history, and rolling average where sufficient data exist. No automatic calorie, body composition or weight goal inference. Optional relative-strength trend can reference nearby recorded weight with dates and caveat. Keep raw weights separate from workout load and do not fill unlogged days with zeros. Make the feature accessible from Body and Progress; do not force entry every workout.

### 7.4 Attendance and reports

Show current weekly target/progress, completed sessions, session lengths, planned versus actual work, and historical consistency. Support report archive with dates, review window, metrics, insights, proposals, evidence and chat entry point. Report data should be reproducible from stored snapshot or input references and versioned analytics. Do not overwrite historical reports on subsequent edits; mark data changes or provide explicit regeneration with revision history.

## 8. Personalized learning profile

Maintain a persistent, inspectable training profile derived from logged history, not model fine-tuning. The raw set/session/event data remain authoritative. Initially use the user's reported habits as provisional priors; replace or refine estimates only with sufficient observations. Keep observation count, time window, last update and confidence/quality flags. See companion for proposed estimation methods and thresholds.

Track per exercise/variant: normal rest, clean set duration, warm-up/setup and transitions where measurable, typical load/reps, completion rates, skips and reasons, fatigue association with later performance, progression patterns, and equipment preferences where explicitly chosen. Track per session/program: average length, exercises/sets actually completed, typical pause/early departure, attendance days, weekly availability patterns, distribution of direct/indirect work, and repeated gaps. Separate clean intervals from interruptions. If Begin Set is not recorded, exact set duration/rest may be unknown; use available proxy measurements with labels and avoid double counting.

Separate four categories of knowledge:
- Explicit preferences: user-controlled and require confirmation to change.
- Observations: derived statistics with provenance, update automatically.
- Inferences: tentative agent conclusions with rationale, confidence and dates; never treat as facts.
- Temporary state: today's fatigue, equipment unavailability, time deadline; expire at session/week boundary as appropriate.

Example: "I am exhausted today" adjusts current session only; "squats always drain me" is a candidate lasting observation/preference to discuss, not a silent permanent change. Distinguish equipment/time skips from exercise dislike. The profile must be queryable by the coach and NOVA through scoped read APIs. Provide a way to inspect and correct durable preferences and reject an incorrect inference.

## 9. AI coach and event-driven assistance

Two independent layers share structured data: deterministic engine (calculations/constraints/plans) and LLM agent (reasoning, explanations, complex tradeoffs). No continuous LLM loop, token stream or model call per set. The agent should follow `apps/gym-app/TRAINING_PRINCIPLES.md` and retrieve relevant personal history, rather than dump the entire database into every prompt. No fresh web research unless explicitly requested and supported by a suitable configured search tool. No fabricated evidence.

### 9.1 Mode A — Embedded chat

Coach tab includes ongoing conversational threads, input box, history, loading/error state, contextual entry points from workouts, exercise history, muscle gaps and reports. Example queries: "Why is bench progress flat?", "Am I doing enough shoulders?", "I can only lift twice this week", "Why do I run out of time after squats?", "Move this exercise to another day". Responses are practical, grounded in recorded data, with expandable evidence references and proposed action cards. Support discussing the same weekly report in the app or with NOVA; avoid two conflicting sources of truth for approvals.

Suggested tool contracts (adapt names to existing repository):

| Tool | Scope |
|---|---|
| `get_workout_history` | Date range, session/set IDs, variants, completed vs planned |
| `get_exercise_progress` | Comparable performance, records, estimate provenance |
| `get_muscle_coverage` | Direct/indirect/estimated coverage and gaps |
| `get_recovery_status` | Last direct exposure and eligibility at requested time |
| `get_training_profile` | Explicit preferences, estimates and confidence |
| `get_goals` | Targets and attendance progress |
| `get_weekly_plan` | Planned dates, availability, changes |
| `get_active_session` | Current state, deadline, plan version, completed work |
| `search_exercises` | Valid exercise variants, equipment and mapping |
| `get_weekly_report` | Stored report and proposals |
| `generate_weekly_plan` | Preview or versioned candidate plan; validated before applying |
| `modify_session` | Proposed/authorized temporary plan patch |
| `propose_routine_change` | Pending durable template patch |
| `propose_preference_change` | Pending goal/preference update |

Tools should accept bounded ranges and structured parameters. Model has no direct unrestricted database writes, arbitrary shell access, or ability to invent exercise IDs. Return machine-readable values with source IDs and enough context for explanations. Store conversation context, prior conclusions, accepted/rejected proposals, and timestamps; avoid unbounded context growth. Use a per-app model configuration and secret management; provider/model not finalized.

### 9.2 Permissions and change review

| Operation | Policy |
|---|---|
| Read data; calculate; recommend | Automatic |
| Change only today's remaining plan when explicitly requested | Allowed after validation, visible and undoable |
| Automatic live replan of uncompleted work | Allowed within constraints, visibly explain and allow undo |
| Temporary weekly availability/plan change requested by user | Allowed after validation; make changes visible and reversible |
| Permanent routine, goal or preference change | Pending proposal; explicit approval required |
| Historical correction/deletion | Explicit user action/authorization; audit and recompute |
| Safety/constraint bypass | Never silently; hard safety rules cannot be bypassed by the LLM |

Proposal card shows current value, proposed value, scope (today/week/permanent), reason, supporting user data, evidence if relevant, and Accept/Reject. Use structured patch/diff and base version, pending/accepted/rejected/expired state. Revalidate at acceptance; don't apply stale proposals blindly. Undo creates a new revision without erasing history. Model suggestions are not applied until server-authorized. Log action origin (user, engine, coach, NOVA), timestamps, old/new values and reasons. Never edit completed sets as a side effect of replanning.

### 9.3 Mode B — Weekly analysis

Generate a stored report once per week before Sunday 10 AM local time. Proposed job start: Sunday 09:45 (agreed in the conversation as the implementation plan; deadline is the user's key requirement). The report should look at trailing 7 days, roughly 30 days, 90 days and all-time where relevant, with explicit dates and sample sizes. Avoid implying a one-week dip is a trend. Include:
- Attendance vs target, time in gym, shorter sessions, planned vs completed work and any repeated omission reasons.
- Strength progression, e1RM/records and plateaus when supported.
- Shoulder coverage and other meaningful muscle gaps, recent direct and indirect work, recovery scheduling conflicts.
- Rest and time estimates, squat/fatigue patterns, consistency, workout efficiency.
- Bodyweight trend if logged, without inventing a weight goal.
- Concise conclusions, two or three useful priorities rather than many generic tips, and actionable proposals that require approval if permanent.

Persist report ID, review start/end/cutoff, generated timestamp, timezone, source metric snapshot or references, rules version, model version, observation/inference distinction, citation references, proposals and delivery state. Report history is accessible from Progress and Coach. Agent updates tentative memory/conclusions; no silent changes to lasting preferences or routines.

### 9.4 Mode C — Live assistance triggers (agreed)

| Event | Behavior |
|---|---|
| Complete a set, edit weight/reps, ordinary rest or short pause | Deterministic only; no LLM |
| Skip one set | Deterministic only |
| Long pause / lost time | Re-evaluate; conditional LLM |
| Change total duration or time remaining | Re-evaluate; conditional LLM |
| Multiple skipped exercises | Re-evaluate; conditional LLM |
| Equipment unavailable | Try valid alternative; conditional LLM |
| Explicit significant fatigue | Re-evaluate; conditional LLM |
| Important planned goal cannot fit, or no valid candidate | Conditional LLM to reason over tradeoffs; cannot violate constraints |
| Weekly availability changes / complex restructuring | Invoke LLM for complex planning (explicit request bypasses cooldown); deterministic validation |
| User asks coach to adjust/generate a different workout | Invoke LLM, validate |
| Weekly scheduled review | Invoke LLM once per report attempt |

Initial configurable trigger thresholds: at least 10 minutes OR 20% of planned duration lost; two or more skipped exercises; significant fatigue reported; material objective conflict; no feasible plan. These thresholds trigger evaluation, not unconditional model calls. First try the deterministic engine; invoke automatically only when a substantive unresolved tradeoff or ambiguity remains. On resume, avoid repeated calls while paused. Debounce related events, default 5-minute automatic cooldown, deduplicate calls by relevant session state; explicit chat/help requests bypass the automatic cooldown. Do not block logging while awaiting AI. Cancel/discard stale responses if session changes, finishes, or a newer plan revision supersedes them. If offline/API down, continue deterministic mode, report the limitation unobtrusively, and allow retry. Do not replay obsolete automatic requests upon reconnect.

Pass compact context: current time/deadline, completed and remaining sets, goal priorities, explicit constraints, recent coverage, eligible catalog, actual learned durations, fatigue, available equipment, current plan revision, and relevant companion rules. Require structured output containing proposed operations, rationale, relevant evidence IDs, estimated duration, and unmet goals/constraints. Validate candidate exercises, load/rep ranges, eligibility, timing and permissions before application. LLM cannot alter the deadline, history, preferences or goals as a side effect of a live replan. Store invocation cause, latency, status, model/token/cost metadata when available, applied/rejected patch and reason; avoid secret leakage in logs.

### 9.5 Evidence and configuration

Use the existing curated `apps/gym-app/TRAINING_PRINCIPLES.md` for scientific reasoning and its reference IDs. No full research retrieval database is needed. A companion machine-readable rule config should encode only operational numerical/default rules, with references/version tags and override scope. Keep scientific claims separate from personal estimates and software heuristics. Provide expandable "Why?" explanations linking the recommendation to actual logged data and the appropriate reference. Optional research in chat is a later integration; no automatic research or silent rewrite of evidence rules.

## 10. NOVA and homelab integration

The gym app is the authoritative source for workout records, goals, plans, reports and proposals. NOVA consumes scoped data and coordinates notifications and scheduling; it does not duplicate the gym database or need to be present during lifting. Reuse existing NOVA gateway, device authorization and notification pipeline after checking their actual contracts. Do not build a parallel notification stack unnecessarily.

### 10.1 Goals and status

Expose a read interface consistent with the homelab's per-app `/goals` concept, and a scoped write/proposal interface if compatible with NOVA permissions. Goal status should include target 4 workouts/week, actual eligible completed sessions, period boundaries/timezone, next proposed workout, recent adherence, and progress/status timestamps. Allow user-approved target updates. NOVA may use the data for weekly checks and suggestions about when to train; it should not fabricate availability or automatically modify goals/routines without authorization. Optional compact status on other dashboards is a future consumer, not a requirement for a TV gym UI.

Suggested status contract (field names illustrative):

```json
{
  "app": "gym",
  "goal": {"type": "weekly_sessions", "target": 4, "completed": 2},
  "period": {"start": "ISO timestamp", "end": "ISO timestamp", "timezone": "configured IANA timezone"},
  "next_workout": {"label": "Upper A", "estimated_minutes": 45},
  "last_completed_at": null,
  "latest_report_id": null,
  "updated_at": "ISO timestamp"
}
```

The payload above is a schema illustration, not personal workout history. A null/unknown field is preferable to an invented value.

### 10.2 Sunday report and notification (critical)

1. Scheduler runs gym analysis Sunday at 09:45 local configured time, with the objective of having it stored by 10:00 AM. Use the homelab's local timezone and handle DST/timezone changes; do not hardcode UTC offset. Coordinate with NOVA's existing weekly-check cadence.
2. Store the completed report transactionally before requesting delivery. At Sunday 10:00, use the existing NOVA notification pathway to send a gym-app notification with a short preview, report ID/deep link, and indication that NOVA can discuss it. Example: "Your weekly gym review is ready. Open the report or ask NOVA about it." Actual summary uses real data. Avoid exposing detailed personal fitness information on the lock screen unless allowed by existing notification preferences.
3. NOVA can retrieve the stored report and pending proposals through authorized tools and discuss the actual contents, not independently regenerate a conflicting analysis. If the user accepts a proposal through NOVA, route through the same gym-app approval/validation workflow; if that write capability does not exist, direct the user to approve in the gym app.
4. On failure, retry with backoff; if not ready at 10:00, do not send a false report-ready notification. Deliver once ready, identify the report period and record delivery. Surface failure in app status/logs. Proposed default: bounded retry attempts followed by visible failed state and manual regenerate control. Verify exact existing scheduler and notification behavior during implementation.
5. Idempotency: use a unique review period key, and a separate delivery dedupe key; scheduler restarts or retries cannot create duplicate reports/notifications. Honor NOVA's actual DND and notification settings rather than bypassing them. Store delivery attempts/status and distinguish queued from actually accepted by the notification service.

The target is a homelab feature to implement, not an active scheduled job already configured in ChatGPT.

### 10.3 Security and integration contracts

Use existing homelab private networking/authentication (e.g. Tailscale and gateway device permissions if supported). Keep raw workout data private, server-side API credentials out of frontend, validate authorization on every route, and scope NOVA read/proposal/write operations. Follow gateway audit conventions. Expose read-only summaries to dashboards rather than full history. Do not expose an unauthenticated public endpoint for convenience. Network loss must not break logging.

## 11. Proposed architecture and storage

Actual framework choices are **PROPOSED DEFAULTS** until repository inspection. Match existing homelab conventions. A mobile-first installable web app/PWA, a backend API (e.g. FastAPI if consistent), a durable relational database (SQLite if appropriate for single-user deployment), and a scheduled worker/job are reasonable candidates. Prefer existing UI components, deployment patterns, reverse proxy and secret management. Native iOS code only if a separately reviewed feature requires it. Candidate hostname `gym.home.arpa` is not yet verified or provisioned.

```mermaid
flowchart LR
    P[Phone UI / local draft store] <--> A[Gym API]
    A <--> D[(Workout database)]
    A <--> E[Deterministic training engine]
    E --> R[Versioned training rules]
    A <--> C[AI orchestrator / tool gateway]
    C --> L[Configured LLM API]
    C --> R
    S[Weekly scheduler] --> C
    S --> N[NOVA notification service]
    NVA[NOVA gateway / weekly checks] <--> A
```

Separate UI, domain services, persistence, rule engine and AI orchestration. Backend is authoritative for validation and synchronization. Frontend handles local timestamps, draft sets, in-session timer rendering and a deterministic/offline fallback. Do not call the LLM directly from the phone. Avoid overbuilding a multi-user distributed architecture for a personal homelab app. Use durable app data outside any Git-reset deployment directory; verify the existing volume/mount strategy. Keep source-controlled templates/rules separate from runtime logs, databases, preferences, agent memory and reports.

### 11.1 Suggested logical entities

Names/types below are proposed; stable IDs and relationships matter more than table names.

| Entity | Key fields / responsibilities |
|---|---|
| `training_preferences` | user ID, goals, priorities, equipment, recovery window, duration, units, version, explicit overrides |
| `muscles` | stable muscle ID, display name, parent/region, map shape key |
| `exercises` / `exercise_variants` | canonical ID, name/alias, equipment, variant/settings, load convention, defaults, active/archived |
| `exercise_muscle_map` | variant ID, muscle ID, stimulus class, mapping version/provenance |
| `routine_templates` / `routine_revisions` | label, ordered exercise/sets/targets, superset grouping, version |
| `weekly_plans` / `planned_sessions` | dates/availability, generation context, session type, proposed targets, status/revision |
| `workout_sessions` | ID, start/end/deadline, status, original/current plan version, time budget, optional fatigue/notes |
| `session_plan_revisions` | snapshot/patch, reason, author, timestamp, remaining exercises and planned sets |
| `workout_exercises` / `workout_sets` | exercise/variant and planned-set links; actual weight, units, reps, set type, optional RIR; start/completion timestamps, mapping version, recommended values |
| `pause_intervals` / `session_events` | pause/resume, time changes, skips/reasons, rest intervals or proxies, equipment, undo/corrections, timestamp and client event ID |
| `bodyweight_entries` | measurement date/time, weight, units, edits |
| `strength_estimates` / `records` | source set, formula/version, e1RM, comparable variant and record type; may be derived/cached |
| `training_profile` | versioned observations, counts, time ranges, uncertainty, derived stats; not raw-history replacement |
| `agent_threads` / `agent_messages` | thread/context, response, citations and timestamps |
| `agent_inferences` / `proposals` | claim/rationale, source IDs, scope, structured patch, base version, approval status and audit |
| `agent_invocations` | mode, trigger, request/state version, result, error, cost metadata, applied/rejected |
| `weekly_reports` / `notification_deliveries` | unique period, snapshots/metrics, analysis, proposals, delivery key/status/attempts |

Prefer normalized raw sets and derived metrics; caches may be rebuilt. Use transactions for writes that affect multiple entities. Ensure unique client-generated event/set IDs for idempotent offline sync. Store timestamps with timezone semantics and canonical units plus original user-entered unit/convention where useful. Null represents unknown, not zero. A set may have zero completed reps only as an explicitly recorded unsuccessful attempt, not a missing log. Version changes should preserve reproducibility.

### 11.2 Suggested API capabilities

Adapt exact URLs to existing API conventions. Use stable JSON schemas, validation, status codes and bounded pagination. Provide authenticated user-level access and scoped gateway tools.

| Resource / operation | Required capability |
|---|---|
| `/goals`, `/status` | Read target, attendance, latest report and next plan; authorized goal change/proposal |
| `/preferences` | Read/update approved preferences and units |
| `/exercises`, `/muscles` | Catalog, mappings, search, substitutions, edits |
| `/routines` | CRUD/archival and revision history |
| `/plans/weekly` | Availability, generate/preview, apply/revise weekly plan |
| `/sessions` | Preview/start/list/load active/history; return authoritative revision |
| `/sessions/{id}/events` | Idempotent set, pause/resume, skip, adjustment and correction events |
| `/sessions/{id}/replan` | Deterministic candidate/apply; conditional AI request |
| `/sessions/{id}/finish` | Idempotently finish and return summary |
| `/analytics/exercises`, `/analytics/coverage`, `/analytics/attendance` | Filterable derived metrics and provenance |
| `/bodyweight` | Log/list/correct bodyweight |
| `/coach/threads`, `/coach/messages` | Chat context and tool-enabled response |
| `/proposals/{id}/accept`, `/proposals/{id}/reject` | Version-checked approval and audit |
| `/reports/weekly`, `/reports/{id}` | Stored review archive/detail and authorized regeneration |
| `/sync` or event batching | Reconcile local workout events, dedupe and report conflicts |

Define errors for stale plan version, invalid exercise/weight convention, recovery conflict, no feasible plan, unauthorized action and duplicate event. Return human-readable explanations where useful. Never mutate state in a GET request. Include a consistent response for no active session and no data.

### 11.3 Offline and reliability requirements

Gym connectivity can be unreliable. After loading needed app/session assets, permit set logging, timer, pauses, skips, finish and manual adjustments without server connectivity. Persist local session/drafts/events durably (IndexedDB or equivalent), queue sync with stable IDs, and visibly indicate unsynced data. On reconnection send events idempotently in causal order, reconcile server state, avoid silent overwriting of completed work, and preserve conflicts for explicit resolution. Avoid two independent authoritative active sessions; if another device starts/edits, show conflict and recover instead of dropping data. If history/cache is stale, flag that planning may lack recent information. Use cached deterministic logic where possible, otherwise allow manual logging and defer recommendations; no network-dependent blocking action in the workout flow.

A session must survive navigation, refresh, phone lock, app close and server restart. Do not rely on continuous background execution. Persist the deadline and timestamps; restore and recompute on reopen. No guarantee of vibration/background notification on all iOS PWA states. Test on actual phone before claiming these features work. Provide clear retry and failure states; never mark a set saved remotely before confirmed sync. Proposed backup/export: reuse homelab database backups, provide user-readable workout history export (JSON/CSV) and migration tests. Export format and retention policy are not yet finalized.

### 11.4 Observability and deployment

Inspect existing Docker/compose, proxy, notification, auth, monitoring and CI practices. Add app health/readiness endpoints and relevant service health checks. Log failures, planner decisions, AI invocation reasons/cost and notification delivery without secrets or unnecessary sensitive data. Track scheduled job last run, report readiness, sync queue issues and model errors. Use a versioned migration and test data separated from actual user history. Keep runtime data in durable mounted storage; deploy/restart must not erase it. Provide configuration examples with placeholders, not real keys. Document recovery and backup restore. No automatic modifications to unrelated NOVA/finance services beyond necessary reviewed integrations.

## 12. Implementation roadmap

Build in vertical slices. Priorities below are proposed implementation order, not a reason to remove confirmed later requirements.

| Phase | Deliverables | Completion condition |
|---|---|---|
| 0 — Inspect and plan | Repository inventory, conventions, notification/API capabilities, dependency/risk review | Report exact existing integrations, choose compatible architecture, identify missing requirements |
| 1 — Reliable logging | Data model, exercise/template seeds, Home/Train, set history, start/pause/resume/finish, timers, basic offline persistence | Phone can complete and recover a workout without AI or losing data |
| 2 — Analytics | e1RM calculator/trends, records, attendance, bodyweight, coverage/muscle map, recovery eligibility | Metrics are reproducible from real sets and accurate after edits |
| 3 — Adaptive engine | Weekly availability, duration-aware generation, substitutions, reprioritization, progression, learning profile | Plans obey constraints and fit estimated budgets; history improves estimates |
| 4 — AI coach | Chat/tools, evidence rationale, proposals/approval, Mode C trigger orchestration | AI is useful, bounded, validated, and unnecessary for basic operation |
| 5 — Reports and NOVA | Sunday review scheduler, report archive, notification, goals/status/report APIs, NOVA discussion | Test Sunday cadence, failure/retry/dedupe and scoped access |
| 6 — Polish | Phone layout review, accessibility, performance, real-device offline/background testing, backups/monitoring | End-to-end scenarios pass and user verifies interaction quality |

Do not call the whole app done when only the logbook works. Conversely, do not block basic logging on the model integration or full visual polish. UI details can be iterated after functional skeleton.

## 13. Acceptance tests and edge cases

Run deterministic unit tests, API integration tests, and real-phone end-to-end tests. Scientific/prescription-specific acceptance scenarios remain in the companion and should also be included in the test suite. All examples here are synthetic test fixtures, not actual user records.

| ID | Scenario | Required result |
|---|---|---|
| S01 | Start a 60-minute session at 16:00, pause 16:20–16:30 | At resume wall time 30 min, unpaused 20 min, deadline 17:00, remaining 30 min |
| S02 | Phone locks or app reloads during pause/rest | Same session/deadline restored; timestamps determine elapsed time |
| S03 | Rest target expires | Alert if supported; elapsed rest keeps running until next set starts |
| S04 | Skip Begin Set and directly complete next set | Record known completion interval, do not claim exact rest/set duration |
| S05 | Rest overlaps explicit pause | Full interval retained; flagged/excluded from clean typical-rest statistics |
| S06 | User enters "10 minutes left" at 16:35 | New explicit deadline 16:45; plan revised; not confused with total duration |
| S07 | Timer reaches zero while lifting | Suggest finish/extension, preserve active state and logs; no forced closure |
| S08 | Finish after three of six planned exercises | Save actual sets, show remaining skipped/uncompleted, no invented reps or failure penalty |
| S09 | Double tap finish or resend same set event | One workout/set and one attendance count |
| S10 | Remove a partially completed exercise | Completed set history intact; only remaining plan removed |
| S11 | Offline set/pause/finish and reconnect | Events restored and synced exactly once; conflicts visible |
| S12 | Backend or LLM unavailable during workout | Logging, timer and feasible deterministic/manual changes continue |
| S13 | User changes equipment/machine variant | Previous comparable history selected; no false cross-variant record |
| S14 | Bench 185 lb × 5 test fixture | e1RM approximately 215.833 lb per companion; displayed as estimate, not tested max |
| S15 | User corrects a previously logged set | Coverage, estimates, records and eligibility recalculate; audit retained |
| S16 | Directly trained muscle 47h ago | Restricted for new session by default; eligible at 48h subject to other constraints |
| S17 | Muscle trained indirectly only yesterday | Indirect work credited, direct-only restriction not activated |
| S18 | Multiple direct sets in same active session | No erroneous between-session block on remaining sets |
| S19 | Two available days with adjacent vs separated dates | Planner distinguishes dates and does not repeat prohibited direct targets |
| S20 | Squat-heavy leg day and fatigue reported | Planner reduces/restructures remaining work under companion, no forced template completion |
| S21 | Ordinary set completion and short pause | Zero LLM calls |
| S22 | Long pause with easy deterministic reduction | Replan, no unnecessary LLM call |
| S23 | Long pause with meaningful unresolved tradeoff | One conditional LLM invocation, validated result, cooldown/dedupe |
| S24 | LLM suggests prohibited muscle, invalid exercise or infeasible plan | Reject; preserve valid plan and log reason |
| S25 | LLM response arrives after new set, plan edit or finish | Stale response discarded or explicitly refreshed; completed work unchanged |
| S26 | Coach proposes permanent routine edit | Pending until explicit approval; rejection leaves template unchanged |
| S27 | Coach requested temporary session edit | Validated visible patch; undo possible; original history unchanged |
| S28 | Bodyweight missing for days | No zero-filled weight entries; trend labels reflect actual data |
| S29 | Sunday job succeeds before 10:00 | Stored report accessible; one notification at 10:00 local through NOVA |
| S30 | Sunday job fails and retry succeeds late | No false ready notice; one late notification with stored report reference |
| S31 | Scheduler restarts or runs twice | Same period key and delivery key prevent duplicates |
| S32 | NOVA asks about report | Authorized retrieval of actual report/metrics/proposals, no independent conflicting report |
| S33 | User rejects an inference or lasting preference | Explicit preferences remain authoritative; inference correction recorded |
| S34 | Sparse/no history | UI distinguishes unknown from low coverage/progression; no fabricated initial weights or reports |
| S35 | Superset A/B logged, one set skipped | Individual history/muscle credits preserved; correct next exercise/rest behavior |
| S36 | DST or timezone offset changes | Sunday cadence follows configured local time; timers use elapsed timestamps; period labels correct |
| S37 | Deployment restart with active workout and prior reports | Durable runtime data retained; no loss from Git checkout/redeploy |

Also verify authentication, unauthorized approval rejection, request schema validation, accessible touch controls, and performance without model calls. Test timers using an injectable clock and fixed fixtures. No real notification should be sent during development tests unless explicitly authorized.

## 14. Confirmed versus outstanding decisions

### Confirmed functional direction

Phone-only active workout interaction; adaptive weekly and session planning; realistic 45–60 minute sessions; pause that does not extend deadline; automatic rest stopwatch with recommendation; set/weight/rep history; direct/indirect muscle coverage and 48-hour direct-only preference; strength tracking/e1RM for bench and squat; bodyweight; flexible routines and supersets; optional RIR; learning from actual behavior; embedded AI chat with proposal flow; algorithm-first conditional LLM invocation; weekly Sunday 10:00 AM NOVA report notification; five-tab Home/Train/Body/Progress/Coach direction. Scientific content and user training settings are in the companion.

### Proposed defaults to verify before committing

Exact UI and branding, PWA versus native wrapper, database/framework/hostname, existing NOVA endpoint and notification contract, specific model/provider and budget, scheduler technology, offline sync details, muscle-map artwork/region granularity, load conventions/increments, approval presentation, report period convention, alert behavior on iOS, backup/export format and deployment wiring. The user has not chosen a final visual design, provided historical sets, specified current lifting weights, or decided exact equipment variants. Do not make those up. The seed workout labels and ambiguity are documented in Section 4.2.

### Definition of done

A working phone application that can record and resume a workout reliably with no LLM dependency; uses actual past data to plan realistically, respects the direct recovery preference, explains muscle gaps, tracks bench/squat e1RM and bodyweight; provides validated agent assistance and durable weekly reports; and integrates with the existing NOVA notification system. Deliver working tests and deployment instructions, record any unresolved limitations, and keep both master design and training principles aligned as the app evolves.
