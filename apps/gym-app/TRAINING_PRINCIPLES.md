# TRAINING_PRINCIPLES

**Version:** 1.0 — 2026-11-27  
**Purpose:** Standing instructions for the homelab gym app, deterministic training engine and AI coach.  
**Scope:** Resistance training for a healthy adult; not medical diagnosis, rehabilitation or a competition peaking program.

## 1. Authority and interpretation

Apply rules in this order: safety and user overrides; explicit personal constraints; strength objectives; sustainable adherence; shoulder hypertrophy; balanced coverage; convenience. A user can explicitly override a preference for a particular session, but do not silently change a permanent preference. Never recommend lifting through sharp pain, dizziness or injury symptoms. Stop the affected exercise and recommend appropriate medical evaluation when warranted. For heavy benching and squatting, encourage suitable safeties or a spotter. Do not prescribe unsupervised maximal tests.

The following labels distinguish kinds of rules:

- **PREFERENCE:** confirmed user requirement, not a universal scientific finding.
- **EVIDENCE:** general finding from research; sources are numbered in Section 15.
- **DEFAULT:** initial configurable software heuristic, not a validated individual optimum.

When numerical rules below are implemented, keep a single versioned machine-readable configuration (e.g. `training_rules.yaml`) aligned with this document. Do not permit the LLM to override deterministic hard constraints or invent new evidence. Treat the defaults as starting points and change them transparently when sufficient individual data warrants it.

## 2. Personal training profile

| Field | Requirement |
|---|---|
| Primary goal | Increase strength, particularly trackable strength on established lifts |
| Secondary goal | Muscle growth, with shoulders prioritized |
| Balance | Moderate importance; address meaningful gaps, not equal volume for every anatomical muscle |
| Attendance | Target four workouts per week; actual availability takes precedence |
| Session duration | Usually 45–60 minutes; user may shorten or extend |
| Recovery | Minimum 48 hours between sessions directly training the same muscle group; indirect work alone does not block scheduling |
| Program | Push/pull/legs is the starting library, not a mandatory rotation |
| Exercise preference | Barbells and machines; dumbbells, cables and bodyweight remain eligible |
| Flexibility | Major routine changes are acceptable when beneficial, subject to approval |
| Supersets | Allowed; preferentially accessory or noncompeting exercises |
| Effort | Exercise-specific; RIR logging optional |
| Squats | Retain where practical; reduce working sets when fatigue or time warrants |
| Deload | Permitted when supported by data or requested |
| Other tracking | Bodyweight; no assumed calorie or bodyweight target |
| Interaction | Phone-first workout logging; no voice workflow required |
| Explanations | Concise recommendation with expandable evidence and citations |

Historical observations supplied by the user (not measured app data): typical sessions contain about four exercises and two to three sets each; leg days often contain three exercises because back squats are draining; the former accessory day was rarely completed; interruptions and early departures occur. Use these as cold-start priors, not permanent facts.

## 3. Strength-first exercise prescription

**Evidence:** Higher resistance loads and multiple sets are useful for maximizing strength; exercise-specific practice matters. Many different prescriptions can build muscle. Exercise order can influence strength gains for the exercises performed first. [1,2,3]

**Defaults:**

| Category | Working sets per exposure | Reps | RIR target | Rest target |
|---|---:|---:|---:|---:|
| Priority barbell strength lift (bench, squat) | 2–3 | 3–6 (existing 5–7 or 5–8 acceptable) | 1–3 | 3–5 min |
| Secondary compound (row, pull-up, press, RDL) | 2–3 | 6–10 | 1–3 | 2–3 min; longer if needed |
| Machine / accessory | 2–3 | 8–15 | 1–3 | 1.5–2.5 min |
| Isolation / lateral or rear delts | 2–3 | 10–20 | 0–2 | 1–2 min; extend if reps suffer |

These are adaptable ranges, not mandatory effort targets for every set. Start with loads established by past performance, not a guessed maximum. For main strength lifts, relatively heavy work (often around 80% of an established 1RM or above) may be useful, but do not force a percentage that conflicts with the rep/effort target or today's readiness. Keep technique, range of motion and exercise variant consistent for comparison. Perform progressive warm-up sets before demanding lifts; record separately from working sets, and include warm-up time in planning. Do not require an exact RIR report. Missing RIR means unknown, not zero.

Use two working sets rather than three when time is tight or squats are especially fatiguing. Do not force extra sets to satisfy a template. A short, high-quality session is preferable to an unfinished unrealistic one. For strength, preserve the priority lift and its rest periods before adding low-value accessory sets.

## 4. Weekly scheduling and session generation

**Evidence:** Full-body and split programs can yield comparable adaptations when training volume is matched. More frequent specific practice may assist strength, with diminishing returns; hypertrophy frequency effects are less clear after accounting for volume. [2,4,5]

Generate from actual available dates/times and the rolling history, including the prior week. Suggested templates (not prescriptions):

| Days available | Starting candidate |
|---|---|
| 1 | Full body with selected priority strength work |
| 2 | Full body A/B if sufficiently spaced; otherwise complementary upper/lower or nonoverlapping targets |
| 3 | PPL, full body or hybrid depending on dates and deficits |
| 4 | Upper/lower twice OR PPL + adaptive strength/coverage day |
| 5–6 | Distributed split or hybrid only if user elects; four remains target |

For four days, compare upper/lower against PPL+adaptive. Upper/lower can provide two weekly bench and lower-body exposures; use a lighter or less demanding second squat exposure if appropriate. PPL+adaptive is familiar and can make up gaps, but may leave squat practice infrequent. Do not assume one split always wins. Try to provide approximately two weekly exposures for priority lifts when dates, fatigue and the 48-hour constraint permit; one is acceptable in a constrained week. Do not compress multiple missed sessions into one oversized workout.

### Session selection algorithm

1. Lock completed work and any exercises the user explicitly keeps. Determine deadline, remaining wall-clock time and eligible direct muscle groups.
2. Generate candidates from established lifts and the exercise library. Exclude contraindicated/explicitly rejected exercises, unavailable equipment and any candidates violating the direct-training constraint. Treat unmapped exercises as uncertain until classified.
3. Reserve time for warm-ups, setup, work sets, rest and transitions. Prefer actual historical duration estimates (median plus a configurable buffer); fallback to prescription-based estimates. Account for interruption variability; leave a default 5-minute buffer when feasible.
4. Prioritize: a meaningful strength exposure on a due priority lift; important movement/muscle gaps; shoulder direct work; complementary accessories; extra sets with diminishing marginal benefit. Prefer familiar comparable variants for strength; use equipment preferences as tie-breakers.
5. Choose a feasible set of exercises and sets, not merely a ranked wish list. Initial 45–60 minute plan: about 3–4 exercises and 2–3 working sets each; more only when predicted to fit. Permit shorter sessions with fewer exercises.
6. Prefer reducing low-priority redundant volume before sacrificing useful rest or a whole movement pattern. Avoid back-to-back demanding exercises when historical fatigue suggests poor completion. Never force a rushed set to meet the clock.
7. Present plan and reason for major deviations from the template. Recalculate when remaining time or conditions change. Keep completed sets immutable unless the user explicitly edits them.

If no feasible plan exists, report the conflict, offer a shorter nonconflicting option or rest, and let the user explicitly override a personal constraint if desired. Never silently break the recovery rule to meet a weekly attendance goal.

## 5. Muscle coverage and recovery

Maintain separate muscle coverage and lift-specific practice models. A bench set can contribute to chest/shoulder/triceps coverage but is only specific strength practice for that bench variant. Do not infer strength gains from generic muscle set counts.

**Evidence:** Pelland et al. found support for fractional accounting of indirect training and diminishing returns to increasing volume. [5] This does not validate a universal biological stimulus coefficient for every muscle/exercise.

**Default coverage model:** each completed working set contributes 1.0 to a muscle classified as direct, 0.5 to a meaningful indirect muscle, and 0 to incidental/stabilizing muscles. Warm-ups are excluded. Keep raw direct and indirect counts alongside weighted totals. Mark easy technique work separately; never mislabel it as hard work or apply a fabricated precise RIR-to-stimulus coefficient. Unknown effort is shown as unknown. Do not divide one set's credit between different direct muscles; the numbers are per-muscle accounting, not conserved units. Never interpret them as percentages of actual growth or recovery.

Example mapping (initial, review exercise variants and individual technique):

| Exercise | Direct targets | Meaningful indirect targets |
|---|---|---|
| Flat barbell bench press | Chest | Anterior delts, triceps |
| Incline press | Chest (clavicular emphasis) | Anterior delts, triceps |
| Overhead press | Anterior delts | Lateral delts, triceps |
| Lateral raise | Lateral delts | Upper traps |
| Reverse fly | Rear delts | Scapular retractors |
| Weighted pull-up | Lats | Biceps, other elbow flexors |
| Chest-supported row | Upper back, lats (variant-dependent) | Rear delts, elbow flexors |
| Back squat | Quads, glutes | Adductors, spinal erectors (variant-dependent) |
| RDL | Hamstrings, glutes | Spinal erectors |
| Leg curl | Hamstrings | — |
| Calf raise | Calves | — |
| Cable crunch | Abdominals | — |

Direct means an intended principal training target under the catalog's documented definition; it is not simply any activated muscle. Multi-target exercises may directly train several groups. Store direct vs indirect at exercise-variant level and allow reviewed corrections. Track anterior, lateral and rear delts separately, while also aggregating shoulders for display. Do not infer three separate recovery restrictions merely because the shoulder category is aggregated.

**48-hour rule (preference):** At the start of a new session, every direct muscle targeted by an exercise must be at least 48 hours past its latest direct working set in an earlier session. Within the same active session, additional direct sets remain allowed. An incomplete session still updates timestamps for completed work. A skipped set, warm-up, incidental use or indirect-only set does not create a hard restriction. Use actual timestamps, not date labels; exactly 48 hours is eligible. When a planned session shifts, recalculate using actual completion times. Significant indirect overlap can generate a soft caution or influence exercise ordering, but must not automatically block the workout. Never label an eligible muscle physiologically recovered; this is a scheduling constraint only. If current symptoms or fatigue conflict, choose lower demand or rest even if the clock permits.

### Identifying gaps and setting volume

Track rolling 7-, 14-, 28- and 90-day direct/indirect sets, last direct/indirect dates, exposures, and adherence. Count separately: muscle-weighted sets, direct sets, and exercise-specific sets. Identify repeated absence of important movement patterns (knee-dominant, hip hinge, horizontal push/pull, vertical push/pull), as well as low stimulus in shoulders, calves, core and other meaningful groups. Lack of isolation alone is not a deficiency.

Start from feasible personal volume rather than a universal minimum. Suggested **review bands**, not prescriptions: around 4–8 fractional working sets per rolling week for nonpriority major groups; around 6–10 for shoulders overall with attention to lateral/rear direct work; increase gradually if recovered, time allows and progress/coverage warrants. Do not treat the shoulder aggregate as a requirement for each head. These numbers are conservative product defaults, not established minimum effective doses. Research supports dose-response with diminishing returns; higher volumes (often around ten or more weekly sets in hypertrophy-focused prescriptions) can help muscle growth, but individual requirements vary. [1,5] Assess trends over 28 days before labeling a persistent deficit. One missed week is a scheduling fact, not a physiological problem. Shoulder priority should not displace main strength work or basic balanced training. Front delts already receive pressing stimulus; prioritize lateral/rear direct work if underserved.

Classify gaps by practical importance: priority strength lift; major movement or muscle persistently missed; personal shoulder priority; optional isolation. Explain what is missing, what indirect stimulus exists, and what would be gained by addressing it. Do not insist on equal volume for all muscle groups.

## 6. Rest timing and fatigue

**Evidence:** Longer inter-set recovery is useful for trained lifters pursuing strength; hypertrophy research does not establish one exact universal optimal rest duration. [6,7]

Automatically start a rest stopwatch when a set is completed. Show elapsed time plus recommended target, signal when target is reached, and continue counting until the next set starts. Record timestamps for start/end if possible; a set-completion-to-set-completion interval is not pure rest, so label it as such if the next start is unavailable. A user may rest longer or shorter. Exclude exercise transitions, explicit interruptions and invalid readings from usual intra-exercise rest estimates, but keep them in wall-clock session duration.

Session deadline = start timestamp + selected duration. Pause does not extend it. Active time excludes explicit pauses; elapsed time does not. Recompute remaining time on resume; only explicit duration change modifies deadline. Record actual elapsed session duration, even if the session exceeds its target. Timers should survive reloads/backgrounding using persisted timestamps, not a client interval alone.

Protect strength-lift rest (initial 3–5 minutes), especially squats. If time is limited, reduce sets or accessories before shortening heavy-lift rest. Adjust rest recommendations from comparable historical sets only after enough data; avoid causal claims from correlations between rest, fatigue and reps. Offer shorter accessories and noncompeting supersets if appropriate.

## 7. Supersets and training effort

**Evidence:** Supersets can reduce session duration while producing similar average long-term strength and hypertrophy outcomes in available research, though acute perceived exertion can increase. [8]

Use opposing or noncompeting accessories (e.g. curls + triceps extensions; calf raises + selected upper-body accessory when eligible). Avoid routinely supersetting heavy bench, squat, RDL or other priority lifts; protect performance and safety. Record each exercise independently and the superset round, actual rests and transitions. If exertion or rep performance degrades, return to straight sets.

**Evidence:** Strength can improve without training to failure; closer proximity to failure appears more relevant to hypertrophy, with uncertainty around exact thresholds. [1,9]

Use optional RIR buttons (0, 1, 2, 3, 4+) and optional energy/fatigue ratings. Prefer 1–3 RIR on heavy compounds, stop at technical breakdown, and never require failed reps. Controlled isolation work may approach failure when appropriate; it is not mandatory. Never prescribe compensatory extra work after an unusually poor session.

## 8. Progressive overload

**Evidence:** Progressively challenging training is important. Historical ACSM guidance provides a broad load-progression approach; exact increments and confirmation criteria here are implementation choices, not proven optimal. [1,10]

Use a stable rep range with double progression as a starting policy. On comparable working sets, recommend the smallest available practical load increment when all planned comparable sets reach the top of the rep range with acceptable technique and effort. Default: one qualifying exposure with recorded appropriate RIR or two with unknown RIR; do not require unplanned extra sets. If a workout was shortened to fewer sets, do not treat that as equivalent to a full prescription; use prior comparable sets or defer the increase. For heavy lifts, typical increments are 2.5–5 lb total on upper-body barbell exercises and 5–10 lb on lower-body exercises when feasible (roughly 2–5%, choose conservative increments). Machine stacks vary; never invent available increments. If the next increment is too large, progress reps or maintain load.

If reps stay within range, maintain load and seek better performance. One poor day: hold or temporarily lower weight as needed. Repeated below-range performance on comparable exposures: investigate effort, rest, fatigue, equipment and scheduling; propose a small reduction (e.g. 2.5–5%) or replan, not an automatic permanent reset. Do not compare different machines, exercise variants, unilateral conventions or technique changes as interchangeable. Keep records and targets in consistent units; store actual weight separately from recommended weight. A user override always wins and is logged.

## 9. Estimated 1RM and strength analytics

For bench press and back squat by default, and optionally other suitable lifts, calculate Epley estimated 1RM from each qualifying working set:

```
e1RM = weight * (1 + reps / 30), for reps >= 2
performed_single_load = weight, for reps == 1
```

A completed single is a performed single, not necessarily a maximal single. Label the displayed one-rep value as performed load unless explicitly tested as a maximum. Never count a failed repetition. Primary e1RM trend uses comparable sets of 2–8 reps; 9–10 reps may be displayed with a lower-confidence label; omit higher-rep estimates from primary trends. Prefer near-maximal, lower-rep sets when comparing estimates. Epley is a stable app convention, not a claim of best accuracy for every lift. Rep-max prediction studies indicate errors vary with rep count and exercise. [11,12]

Show per-set estimate, session best qualifying estimate, historical trend, and separate actual records (heaviest load, best rep performance, explicitly tested max). Store unrounded estimates, formula/version, source set, RIR if provided, and exercise variant. Epley does not incorporate RIR in the main trend; an optional separate effort-adjusted estimate may be explored later, clearly labeled. Avoid interpreting small fluctuations as proven strength changes. Show rolling trends (e.g. median of last 3 comparable sessions) alongside raw session points. Do not use e1RM alone to prescribe a true max attempt.

Track bodyweight voluntarily, with units and date; display raw observations and a 7-day rolling average when sufficient entries exist. Do not assume missing days are zero. Optionally display bench/squat e1RM relative to nearby bodyweight, with date/measurement caveat. Never infer a weight-loss or weight-gain goal or body composition from weight alone.

## 10. Fatigue, plateaus and deloading

Track exercise completion, rest, comparable rep/weight trends, optional RIR, user fatigue and skipped-exercise reasons. Distinguish time/equipment limitations from fatigue. For the user's squat fatigue, initially plan two working sets when appropriate, retain sufficient rest, and consider moving calves/core or additional posterior-chain work to eligible days. A lighter squat exposure or machine alternative can supplement, not automatically replace specific practice. Favor leg sessions that fit the user's real three-exercise pattern.

**Default review triggers (not diagnoses):** 2–3 comparable exposures showing declining performance, or no improvement over 4–6 exposures despite consistent attendance, or repeated fatigue-driven omissions. Require supporting context and distinguish normal variability, a shortened session, unfamiliar equipment and missing data. A single bad session is not a plateau. If fatigue persists, propose a temporary lighter week (e.g. reduce working sets by 30–50%, keep loads manageable and avoid failure; approximately one week), then reassess. Do not schedule mandatory deloads or claim that a fixed protocol is proven superior. Deload evidence includes expert consensus with limited direct experimental evidence. [13]

## 11. Learning from actual behavior

Keep raw data authoritative and learn an auditable profile from it. For each exercise/variant estimate work-set duration, noninterrupted rest, setup/transition time, completion frequency and comparable performance. Start with medians after at least five clean observations where possible; use global defaults until then. Keep observation count, date range and uncertainty. Use a rolling window (default 8 weeks), retaining all-time history separately. Learn frequent fatigue patterns and skipped exercises, but distinguish explicit dislike, time pressure, equipment and fatigue. Do not infer a lasting preference from one choice. Changes to preferences require user confirmation.

When a program routinely fails to fit, shorten future prescriptions rather than penalizing adherence. Track completed sessions and completed sets, separately from planned sets. Report interruptions and early departures descriptively. A legitimate shorter workout can count toward attendance; avoid inflating attendance with duplicate or empty sessions (default at least one logged working set; configurable).

## 12. AI operating policy

**Mode A: on-demand coach.** Read history, exercise progress, muscle coverage, recovery timestamps, goals, training profile, routines and weekly plan via structured tools. Provide concise recommendation, personal evidence, expandable rationale and citation IDs. If uncertain, say why. Propose permanent changes to routines/goals/preferences and require approval. Session-only changes can be applied when requested or automatically under Mode C, with visible reason and undo. History may only be corrected with explicit authorization. Never fabricate logged data or citations.

**Mode B: weekly review.** Generate Sunday at 09:45 local configured time, ready by 10:00; use the existing NOVA notification service for the 10:00 delivery, including a reference to the stored report. Expose a read API for NOVA to retrieve and discuss findings and proposed changes. Review rolling 7, 28/30, 90-day and all-time metrics as appropriate; show actual attendance against four, planned vs completed work, strength/e1RM trends, shoulder and broader coverage, fatigue, time/rest patterns, and bodyweight if logged. Distinguish observations from inference and actionable suggestions. Limit to a few high-value proposals; no silent permanent edits. Store report, evidence references, data coverage and timestamp; retry on failure and notify when ready rather than send a false success. Make the job idempotent per review period and avoid duplicate notifications. This specifies the homelab implementation, not an already deployed schedule.

**Mode C: live session assistance.** Deterministic calculations always run; LLM is event-driven, not persistent. Never invoke for ordinary set completion, weight/reps entry, normal rest, short pause or single skipped set. On a long pause, duration change, multiple skips, unavailable equipment, or explicit fatigue, run the deterministic planner first. Call LLM only if a meaningful goal conflict or ambiguous multi-constraint tradeoff remains. Initial event thresholds: loss of at least 10 minutes OR 20% of planned duration; two skipped exercises; important planned targets cannot fit; significant fatigue reported; no suitable candidate under recovery constraints. These trigger evaluation, not unconditional API calls. Explicit coach requests, complex weekly restructuring, and scheduled reports invoke the LLM directly. Batch events, use a default 5-minute cooldown for automatic calls (explicit requests bypass it), and avoid repeat calls for the same session state. If offline/API unavailable, use the deterministic plan and show limitation. Never block logging while awaiting a response.

Pass remaining wall-clock time, completed sets, exercise options, availability, recent coverage, eligibility, priorities, effort/fatigue and relevant training principles. Require structured output of proposed changes, reason, constraints and evidence IDs. Validate every proposed plan in the deterministic engine before applying; reject unknown exercises, infeasible durations, invalid weights or recovery conflicts. Discard stale responses after relevant state changes. Preserve completed work. Log recommendations, accepted/rejected changes and outcomes.

## 13. Evidence governance and explanations

Use the curated references below as the initial knowledge base; no full paper database required. Cite primary research or reviews only for claims they support. Distinguish population averages from personal observations and default heuristics. Prefer current synthesis over outdated guidance where they conflict. Optional user-initiated research can add cited context; it must not silently rewrite the rules. Changes to core evidence guidelines are versioned and reviewed. No weekly web searches are required. Do not claim scientifically exact muscle activation, readiness scores, recovery percentages, or individualized optimal set counts.

Example explanation format: 'Keep bench rest at 3 minutes (strength priority). You completed fewer reps after shorter rests in three comparable sessions (association, not causation). Longer rest can support strength in trained lifters [6]. Next session: keep the same weight and observe.'

## 14. Acceptance scenarios for the planner

| Scenario | Required outcome |
|---|---|
| Two available sessions, 72 h apart | Consider two full-body sessions; prioritize strength and coverage |
| Two sessions only 24 h apart | Avoid repeating direct targets; use complementary sessions or explain conflict |
| Bench yesterday, triceps only indirectly involved | Triceps isolation remains eligible unless another direct session restricts it; may show overlap caution |
| Squats completed 47 h ago | No direct quad/glute training by default until 48 h |
| User pauses 10 min in a 60 min workout | Wall-clock deadline unchanged; replan after resume if needed |
| User stops after 2 squat sets | Save both sets; direct recovery timestamps update; no missing-set penalty |
| Only 10 min left after pressing | Prefer an eligible high-value accessory if it fits; do not rush heavy work |
| 185 lb × 5 bench | e1RM = 215.833 lb internally; show rounded display; not a true max |
| Unknown RIR | Never assume failure or perfect readiness |
| Machine differs from previous session | Separate variant history; do not claim a record across machines |
| LLM returns an infeasible exercise | Reject and retain deterministic feasible plan |
| Weekly report fails | Retry and deliver once ready; no duplicate or false success notification |

## 15. Research references

[1] Currier BS et al. (2026). American College of Sports Medicine position stand: Resistance training prescription for muscle function, hypertrophy, and physical performance in healthy adults: an overview of reviews. *Medicine & Science in Sports & Exercise*, 58(4), 851–872. https://doi.org/10.1249/MSS.0000000000003897

[2] Currier BS et al. (2023). Resistance training prescription for muscle strength and hypertrophy in healthy adults: a systematic review and Bayesian network meta-analysis. *British Journal of Sports Medicine*, 57, 1211–1220. https://doi.org/10.1136/bjsports-2023-106807

[3] Nunes JP et al. (2021). What influence does resistance exercise order have on muscular strength gains and muscle hypertrophy? A systematic review and meta-analysis. *European Journal of Sport Science*. https://doi.org/10.1080/17461391.2020.1733672

[4] Ramos-Campo DJ et al. (2024). Efficacy of split versus full-body resistance training on strength and muscle growth: a systematic review with meta-analysis. *Journal of Strength and Conditioning Research*, 38, 1330–1340. https://doi.org/10.1519/JSC.0000000000004774

[5] Pelland JC et al. (2026; online 2025). The resistance training dose response: meta-regressions exploring the effects of weekly volume and frequency on muscle hypertrophy and strength gains. *Sports Medicine*, 56, 481–505. https://doi.org/10.1007/s40279-025-02344-w

[6] Grgic J et al. (2018). Effects of rest interval duration in resistance training on measures of muscular strength: a systematic review. *Sports Medicine*, 48, 137–151. https://doi.org/10.1007/s40279-017-0788-x

[7] Singer et al. (2024). Give it a rest: a systematic review with Bayesian meta-analysis on the effect of inter-set rest interval duration on muscle hypertrophy. *Frontiers in Sports and Active Living*, 6, 1429789. https://pubmed.ncbi.nlm.nih.gov/39205815/

[8] Superset versus traditional resistance training prescriptions: a systematic review and meta-analysis exploring acute and chronic effects on mechanical, metabolic, and perceptual variables (2025). *Sports Medicine*. https://doi.org/10.1007/s40279-025-02176-8

[9] Robinson ZP et al. (2024). Exploring the dose-response relationship between estimated resistance training proximity to failure, strength gain, and muscle hypertrophy: a series of meta-regressions. *Sports Medicine*, 54, 2209–2231. https://doi.org/10.1007/s40279-024-02069-2

[10] ACSM (2009). Progression models in resistance training for healthy adults. *Medicine & Science in Sports & Exercise*, 41, 687–708. Historical guidance, superseded in general scope by [1]; used only as context for load progression. https://pubmed.ncbi.nlm.nih.gov/19204579/

[11] Reynolds JM, Gordon TJ, Robergs RA (2006). Prediction of one repetition maximum strength from multiple repetition maximum testing and anthropometry. *Journal of Strength and Conditioning Research*, 20, 584–592. https://pubmed.ncbi.nlm.nih.gov/16937972/

[12] LeSuer DA et al. (1997). The accuracy of prediction equations for estimating 1-RM performance in the bench press, squat, and deadlift. *Journal of Strength and Conditioning Research*. https://www.scienceopen.com/document?vid=10d8f5e1-fe32-4a85-bbdc-e05d05071131

[13] Integrating deloading into strength and physique sports training programmes: an international Delphi consensus approach (2023). *Sports Medicine - Open*, 9, 87. Expert consensus, not a randomized trial. https://doi.org/10.1186/s40798-023-00633-0

**Review limitation:** Initial targeted literature review, not a formal systematic review; some sources were checked through abstracts and publisher summaries rather than complete articles. Exercise mapping, time/volume thresholds, progression confirmation logic and scheduling rules require practical testing and versioned refinement. No personal workout dataset has been collected yet; all individual predictions are provisional.
