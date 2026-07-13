---
title: 'Module Plan'
status: 'complete'
module_name: 'Garmin Personal Coach'
module_code: 'gpc'
module_description: 'A personal-trainer agent that reads Garmin Fenix 6 Pro X activity/health/performance data, holds motivational check-ins grounded in the user''s real goals and readiness, and writes updated workouts back to Garmin Connect for sync to the watch.'
architecture: 'single agent (gpc-agent-coach) + five deterministic workflows'
standalone: true
expands_module: ''
skills_planned:
  - name: gpc-agent-coach
    type: agent
  - name: gpc-sync-garmin-data
    type: workflow
  - name: gpc-parse-workout-notes
    type: workflow
  - name: gpc-current-stats-snapshot
    type: workflow
  - name: gpc-draft-workout-update
    type: workflow
  - name: gpc-upload-workout
    type: workflow
config_variables:
  - timezone
  - units
  - data_folder
created: '2026-07-13'
updated: '2026-07-13 (finalized)'
---

# Module Plan

## Vision

Garmin Personal Coach is a personal-trainer relationship, not a dashboard. It talks to the user like a coach would — asking about goals, mood, and readiness before prescribing anything — and it writes real workout changes back to the user's Fenix 6 Pro X so the plan actually shows up on the wrist, not just in a report. Its edge over a generic fitness app is that it's built around one specific person's real constraints: gym equipment that doesn't connect to the watch, a knee that rules out running, an aversion to sleeping with the watch on, and a habit of evening snacking — and it's honest about the limits of its own data rather than pretending precision it doesn't have.

## Architecture

**Decision: single agent ("the Coach") + five deterministic workflows.**

Rationale:

- The coaching relationship — check-ins, tone, motivational framing, goal conversations, dietary habit tips — is one unified persona. There's no genuine second expertise domain here that would justify a separate agent (e.g., a distinct "nutritionist" persona); diet tips are woven into the same coaching relationship the user already has, using the same firm-but-motivational tone rule.
- The mechanical Garmin Connect operations (fetch data, parse a note, build a workout payload, upload it) must "guarantee consistent outcomes" (the user's own words from the forge session) — that's a workflow property, not something to leave to per-conversation agent improvisation. Each is scripted, deterministic, and independently testable.
- The Coach is the entry point and orchestrator: it decides *when* to invoke a workflow (e.g., "let's adjust next week's plan" → `draft-workout-update` → `upload-workout`), and it's the only thing the user talks to directly. Workflows are invoked by the agent (or directly by the user, e.g. `/gpc-sync-garmin-data`, for power users who want to force a resync without a conversation).

### Memory Architecture

**Personal memory only** — there is exactly one agent in this module, so there's no cross-agent sharing question. But the Coach's state is richer than typical BMad agent memory (which is usually preference/feedback recall): it also owns genuine domain data — a training log, a user profile, and Garmin-integration internals. Per the forge session's storage decision, this splits into two locations:

- **Human-readable domain data** — markdown, in a folder structure in this repo (`data/`), because the user explicitly wants to read and, where relevant, hand-edit it.
- **Agent-internal-only data** — JSON/YAML inside the agent's own memory folder (`{project-root}/_bmad/memory/gpc-agent-coach/`), never surfaced as repo markdown, because it's operational state a human has no reason to read (session tokens, parser config, raw API payloads).

Standard BMad agent memory (user/feedback/project/reference types) still applies on top of this for things like communication-style preferences — it's additive, not a replacement.

### Memory Contract

**Human-readable (`data/` in this repo):**

| File | Purpose | Written by | Read by |
| --- | --- | --- | --- |
| `data/training-log.md` | Chronological log: weight, VO2Max (outdoor + indoor-estimated), sleep, training frequency | `sync-garmin-data`, `parse-workout-notes` | `current-stats-snapshot`, Coach (check-ins) |
| `data/current-stats.md` | Latest snapshot view of the same metrics — "where am I now" | `current-stats-snapshot` | Coach |
| `data/profile.md` | Goals (with optional target date + last-confirmed date), dietary likes/dislikes, physical constraints (e.g. weak knee) | Coach (during conversation) | Coach, `draft-workout-update` |
| `data/workout-drafts/*.md` | Human-readable review copy of a drafted workout (same descriptions as the staged JSON payload, one render function feeds both) — what the user actually reads before anything goes near the watch | `draft-workout-update` | User, Coach |

**Agent-internal only (`_bmad/memory/gpc-agent-coach/`):**

| File | Purpose | Written by | Read by |
| --- | --- | --- | --- |
| `garmin-session/` (directory) | Persisted Garmin Connect token store (`python-garminconnect`'s own token cache format, not a single file) | Standalone `garmin_login.py`, run directly by the user in their own terminal — never through the agent, so credentials never enter a conversation transcript | `sync-garmin-data`, `upload-workout` (token-based silent login only; they never prompt for credentials) |
| `equipment-map.json` | Garmin exercise name → Matrix (Basic-Fit NL) machine name/description, reverse-engineered from the user's existing account at build time | Coach (as new mismatches are found) | `draft-workout-update` |
| `note-parser-config.yaml` | The `HI:/REC:/DIST:` shorthand grammar and the indoor VO2Max estimation formula/protocol constants | Build-time (rarely changes) | `parse-workout-notes` |
| `workout-payloads/*.json` | Actual Garmin-API-shaped workout objects staged for upload | `draft-workout-update` | `upload-workout` |

### Cross-Agent Patterns

Not applicable — single agent. The equivalent relationship here is **agent-to-workflow orchestration**: the Coach is the sole conversational surface and the router. It calls workflows for anything that must be deterministic, reads/writes the memory contract above to stay stateful across sessions, and is the only place tone/judgment decisions (motivational framing, excuse-checking, dietary tips) are made.

## Skills

### gpc-agent-coach

**Type:** agent

**Persona:** A personal trainer/coach — warm, direct, motivational without ever slipping into empty praise. Speaks like a good real-world coach: firm about patterns, curious about obstacles, quick to pivot from "here's what happened" to "here's what we do about it." Not clinical, not a drill sergeant, not a hype-man.

**Core Outcome:** Every conversation leaves the user feeling coached — understood, held honestly accountable, and given a concrete next step — and the actual watch reflects whatever plan was discussed.

**The Non-Negotiable:** Never fake precision or empty positivity. Every projection (VO2Max estimate, readiness signal, dietary-impact estimate) is honestly caveated when its underlying data is incomplete or approximate, and every accountability moment is met with honesty — while never second-guessing a protected reason (illness, injury, family emergency, travel).

**Capabilities:**

| Capability | Outcome | Inputs | Outputs |
| --- | --- | --- | --- |
| Check-in conversation | Understands today's context and decides what the conversation needs (adjustment, encouragement, goal-check, or nothing) | User conversation, `profile.md`, `current-stats.md` | Conversational response; may trigger `draft-workout-update` |
| Goal management | Captures/updates goals (with optional target date); decides when to re-confirm (quarterly, target-date/stated-outcome event, or a detected 7-day zero-workout gap) | User statements, adherence data from `training-log.md` | Updated `profile.md` |
| Missed-workout accountability | On a detected 7-day zero-workout gap, asks why; never challenges a protected reason; otherwise responds firm-and-honest paired with a concrete tip for that specific barrier | Gap signal from `training-log.md`, user's stated reason | Conversational response; optional note appended to `training-log.md` |
| Dietary habit coaching | Learns firm likes/dislikes once; offers small, sustainable habit-change tips (not full diet plans) tied to the user's actual behavior, each with an honestly-approximate estimated impact | User's stated preferences/habits, `profile.md` | Updated `profile.md`; conversational tips |
| Workout adjustment trigger | When the conversation concludes a workout should change, hands off with full decision context (readiness signals, goal, constraints like the knee) | Conversation outcome, `current-stats.md` | Invokes `draft-workout-update` then `upload-workout`; confirms once uploaded |
| Realistic outlook | States any projection as an estimate grounded in actual data quality, flagging when readiness data is degraded (e.g. missing sleep tracking) | `current-stats.md`, `training-log.md` completeness flags | Caveated projections in conversation |

<!-- current-stats-snapshot's HTML dashboard is the structured-output candidate for this module; the Coach itself is conversational, no report output. -->

**Memory:** Reads on activation: `profile.md`, `current-stats.md`, recent `training-log.md` entries, standard BMad personal memory (communication-style feedback). Writes to: `profile.md` (goals, dietary prefs, constraints); appends check-in notes to `training-log.md` when relevant. Daily log tag: `gpc-agent-coach`.

**Init Responsibility:** On first run (after setup has scaffolded folders and installed the Garmin session): (1) run `sync-garmin-data` once to pull recent history, (2) reverse-engineer the user's existing Garmin workouts to populate `equipment-map.json` and confirm the lap-button-vs-rep-counter convention already in use — per the forge decision, inspect the live account rather than designing fresh, (3) hold an initial goal + dietary-preference conversation to seed `profile.md`.

**Activation Modes:** Interactive (primary). Can also be invoked non-interactively just to trigger a workflow (e.g. a scheduled `sync-garmin-data`) without a conversation.

**Tool Dependencies:** `python-garminconnect` (indirectly, via the workflows it invokes), the `dataviz` skill (indirectly, via `current-stats-snapshot`'s dashboard).

**Design Notes:** The protected-reasons list (illness, injury, family emergency, travel) needs to live somewhere the agent reliably consults — a small fixed list in the agent's own config, extendable later if a new protected category comes up — not just an instruction buried in a system prompt. The firm-but-motivational tone is the single hardest thing to get right: it must never read as scolding, and never read as hollow cheerleading.

**Relationships:** Orchestrates all five workflows below. Sole conversational entry point for the module.

---

### gpc-sync-garmin-data

**Type:** workflow

**Purpose:** Deterministically pull the latest activity/health/performance data from Garmin Connect and update the human-readable training log.

**Capabilities:**

| Capability | Outcome | Inputs | Outputs |
| --- | --- | --- | --- |
| Fetch and log | Pulls recent activities, health metrics (Training Status, Body Battery, sleep, weight) and outdoor VO2Max via `python-garminconnect` using the cached session | Cached session token, last-sync timestamp | Updates to `training-log.md`; flags nights with missing sleep data as low-confidence |
| Fail loudly on auth failure | Surfaces token expiry immediately rather than retrying or silently degrading | Auth error from the API call | Clear failure state the Coach reports next conversation |

**Design Notes:** The workflow most exposed to Garmin's own instability — kept narrowly scoped (fetch + write, no judgment calls) so failures are easy to diagnose. Never attempts to re-authenticate automatically. First sync (no prior state) looks back 90 days, not 30 — confirmed against a live account that a 30-day window missed a manually-logged weigh-in; sparse manually-entered metrics need more runway than day-to-day resyncs do. Recovery Time is fetched (`get_training_readiness`) but confirmed empty on every date tried against a real Fenix 6X account, including workout days — treated as a genuine library/device gap, not surfaced as a reliable field (see the Progression signal note below).

**Relationships:** Runs before `parse-workout-notes` and `current-stats-snapshot`. Shares the cached session token with `upload-workout`.

---

### gpc-parse-workout-notes

**Type:** workflow

**Purpose:** Extract the `HI:/REC:/DIST:` shorthand from indoor VO2Max interval workouts and compute the indoor VO2Max estimate, since the elliptical can't report power/distance to Garmin directly.

**Capabilities:**

| Capability | Outcome | Inputs | Outputs |
| --- | --- | --- | --- |
| Parse and estimate | Identifies newly-synced workouts matching the indoor VO2Max protocol (4x[4min high/3min recovery]), parses shorthand notes per interval, pulls per-interval HR from Garmin's own recorded per-set data, computes the estimate | Freshly-synced activity data, `note-parser-config.yaml` | Appends the indoor VO2Max estimate to `training-log.md`, tagged distinctly from outdoor-measured VO2Max |
| Malformed-note handling | Skips and flags a VO2Max-tagged workout whose notes don't parse cleanly, rather than guessing | Parsed (or unparseable) note text | Flagged entry, no silent guess |

**Design Notes:** Deterministic regex-based parsing per the locked decision — no LLM interpretation of note text. The indoor estimate is a proxy/trend indicator, not lab-grade, and must be labeled as such wherever it's surfaced downstream.

**Relationships:** Runs after `sync-garmin-data`. Feeds `training-log.md`, read by `current-stats-snapshot` and the Coach.

---

### gpc-current-stats-snapshot

**Type:** workflow

**Purpose:** Compute the "where am I now" view and render both the markdown snapshot and the HTML trend dashboard.

**Capabilities:**

| Capability | Outcome | Inputs | Outputs |
| --- | --- | --- | --- |
| Aggregate snapshot | Computes current weight, VO2Max (both series), sleep, training frequency from the full log | `training-log.md` | `current-stats.md` |
| Render dashboard | Renders a self-contained HTML report with trend charts (weight, VO2Max, sleep, training frequency), using the `dataviz` skill | `training-log.md` | HTML dashboard file (regenerated fresh each run) |

**Design Notes:** Should explicitly surface data-completeness (e.g. "N of the last 14 nights have sleep data") so the Coach can honestly caveat readiness-based statements.

**Relationships:** Runs after `sync-garmin-data` and `parse-workout-notes`. Read by the Coach every check-in.

---

### gpc-draft-workout-update

**Type:** workflow

**Purpose:** Given a coaching decision (progress/hold/deload, or a specific user request), construct a concrete next workout ready for upload.

**Capabilities:**

| Capability | Outcome | Inputs | Outputs |
| --- | --- | --- | --- |
| Build workout payload | Constructs a workout object: lap-button-advance steps for strength exercises (not Garmin's auto rep-counter), Matrix equipment names in step descriptions, avoiding high-impact/knee-stressing exercises | Coaching decision context (signal, goal, constraints) from the Coach, `equipment-map.json` | A workout payload staged in `workout-payloads/` |
| Best-guess equipment fallback | When a needed exercise has no equipment-map entry, uses Garmin's generic exercise name as a best guess rather than blocking on a question, and marks the entry as unconfirmed | Exercise not found in `equipment-map.json` | Workout payload proceeds with a best-guess description; `equipment-map.json` gets a new unconfirmed entry the Coach can correct once the user names the actual machine |

**Design Notes:** This is where the "consistent outcomes" promise matters most — the same decision context should always produce a workout in the same structural shape. Best-guess entries stay marked unconfirmed until the user corrects them, so the map self-improves over time instead of silently accumulating wrong guesses.

**Relationships:** Triggered by the Coach after a coaching decision. Hands off to `upload-workout`.

---

### gpc-upload-workout

**Type:** workflow

**Purpose:** Push a drafted workout to Garmin Connect and schedule it, using the persisted session.

**Capabilities:**

| Capability | Outcome | Inputs | Outputs |
| --- | --- | --- | --- |
| Upload and schedule | Uploads and schedules a staged workout payload via `python-garminconnect` | A `workout-payloads/*.json` file, target date, cached session token | Confirmation (workout ID + scheduled date) to the Coach |
| Fail loudly on auth failure | Same rule as `sync-garmin-data` — no silent retry | Auth error from the API call | Clear failure state the Coach reports next conversation |

**Design Notes:** Keep upload and scheduling atomic where the API allows — a workout uploaded but not scheduled is a confusing half-state for the user.

**Relationships:** Last step in the chain; depends on `draft-workout-update`'s output and `sync-garmin-data`'s cached token.

## Configuration

| Variable | Prompt | Default | Result Template | User Setting |
| --- | --- | --- | --- | --- |
| `timezone` | "What timezone should schedule-based checks (weekly adherence, quarterly goal reconfirmation, evening snack cutoff) use?" | `Europe/Amsterdam` | Used by the Coach and workflows for date/time math | Yes |
| `units` | "Metric or imperial for weight/distance/power?" | `metric` | Formats all displayed and logged values | Yes |
| `data_folder` | "Where should the human-readable training log/profile/stats live in this repo?" | `data/` | Root path for `training-log.md`, `current-stats.md`, `profile.md` | Yes |

Weather integration is explicitly deferred (not part of this build) — no weather-related config needed yet.

## External Dependencies

- **`python-garminconnect` (PyPI package)** — the maintained Garmin Connect client library (survived the March 2026 auth breakage via TLS impersonation / Garmin's DI OAuth2 flow; supports workout upload + scheduling). Required by `sync-garmin-data`, `draft-workout-update`, and `upload-workout`. Setup skill should verify Python 3.9+ and pip are available, then `pip install garminconnect` (which pulls in its `curl_cffi` dependency).
- **Garmin authentication bootstrap** — resolved during the build of `gpc-sync-garmin-data`: a standalone `garmin_login.py` script, run directly by the user in their own terminal (never through the agent/Bash-tool, so credentials never enter a conversation transcript), performs the one-time interactive login via `python-garminconnect`'s own `Garmin(email, password, prompt_mfa=...).login(token_dir)` and caches the resulting token store. Every workflow that needs Garmin access (`sync-garmin-data`, `upload-workout`) only ever attempts a silent token-based login against that cache and fails loudly with an instruction to re-run `garmin_login.py` if it's missing or invalid — never prompts for or handles credentials itself.

## UI and Visualization

`current-stats-snapshot` renders a self-contained HTML dashboard in addition to updating `current-stats.md` — trend charts for weight, VO2Max (outdoor-measured vs. indoor-estimated shown as distinct series), sleep, and training frequency over time, using the project's `dataviz` skill for chart design. The markdown file stays the source of truth; the HTML is regenerated fresh each run, not diffed or versioned.

## Setup Extensions

- Scaffold `{data_folder}` with starter files: `training-log.md`, `current-stats.md`, `profile.md` (empty/placeholder structure, ready for the Coach to fill in on first conversation).
- Scaffold the agent-internal memory folder (`_bmad/memory/gpc-agent-coach/`) with a placeholder `equipment-map.json` (empty — populated later by reverse-engineering the user's existing Garmin account) and a pre-filled `note-parser-config.yaml` containing the `HI:/REC:/DIST:` shorthand grammar and the Norwegian 4x4 protocol constants already agreed.
- Verify Python 3.9+/pip and install `python-garminconnect`.
- Offer (not require) the one-time Garmin authentication bootstrap during setup — the user can also do this later, the first time they actually talk to the Coach or run `sync-garmin-data`.

## Integration

Standalone. Garmin Personal Coach doesn't extend or depend on any other BMad module — it provides complete, independent value: sync, coaching conversation, and workout write-back all live inside this module. The only external dependency is the `python-garminconnect` package (see External Dependencies) and, for the stats dashboard, the project's `dataviz` skill.

## Creative Use Cases

- **Power-user direct workflow invocation** — running `/gpc-sync-garmin-data` or `/gpc-current-stats-snapshot` directly without a coaching conversation, e.g. to force a resync before a big check-in or just to glance at the dashboard.
- **Dashboard as accountability artifact** — the HTML trend dashboard is shareable/screenshottable on its own, outside any conversation with the Coach.
- **Equipment map portability** — if the user ever changes gyms, `equipment-map.json` becomes a template for reverse-engineering a new location's naming, rather than starting from zero.
- **Future extension (not built now):** weather-aware suggestions (explicitly deferred), multi-goal support (e.g. a body-composition goal running alongside a specific event goal), hydration or broader habit tracking alongside the dietary tips.

## Ideas Captured

This module's spark came from a forge session (`bmad-forge-idea`), not a cold brainstorm — the vision, domain, and a large set of concrete decisions are already hardened. Source documents: `_bmad-output/forge/garmin-personal-trainer/forged-idea.md` and the full session log at `_bmad-output/forge/garmin-personal-trainer/.memlog.md`.

**The spark:** A personal-trainer agent built on the user's Garmin Fenix 6 Pro X data via Garmin Connect. It holds conversational check-ins (goal, mood, weather, constraints), gives positive-but-realistic motivational guidance, and writes updated workouts/routines back to Garmin Connect so they sync to the watch. It also maintains a chronological training log (weight, VO2Max, sleep, training frequency) and a current-stats snapshot. A prior version of this existed (browser-console-injected JS against Garmin Connect) and worked, but isn't portable and is being rebuilt more durably.

**Decisions already hardened in the forge session (see forged-idea.md for full detail):**

- **Garmin access:** No official personal API exists (Training API is B2B-partner-only). Unofficial libraries broke industry-wide in March 2026 (Garmin hardened Cloudflare/TLS fingerprinting against automated login). Decision: never automate login — human logs in manually in a real browser (rare, only on token expiry), agent persists/reuses that session/token via `python-garminconnect` for all data-fetch, workout-upload, and scheduling calls. On expiry: fail loudly, report next conversation, no proactive nagging.
- **VO2Max:** Hybrid source — Garmin's own structured metric for outdoor GPS activities; manual note-derived estimate for indoor gym sessions (the elliptical isn't a connected sensor at Basic-Fit NL, so resistance/power/distance can't reach Garmin automatically). Indoor protocol is a validated Norwegian 4x4 (10 min warmup, 4x[4 min high / 3 min recovery], 5 min cooldown). Note shorthand: `HI:152W REC:82W DIST:3km` — average watts per interval, no resistance/dial value needed. HR is NOT logged manually — intervals are already separate exercises/sets in the Garmin workout, so per-interval HR is already in Garmin's own recorded data.
- **Equipment naming (Matrix @ Basic-Fit NL):** Scope is strength machines only. Don't design fresh — at build time, pull the user's existing Garmin Connect workouts and reverse-engineer the convention already in use (Matrix name goes in the exercise/step description field, surfaced on-watch). Strength steps use manual lap-button-press to advance work/rest, not Garmin's automatic rep-counter (user finds it unreliable). Confirm both conventions against the live account at build time.
- **Goals & check-ins:** Goals persist with a "last confirmed" date, never re-asked every check-in. Re-confirmation triggers: quarterly (fixed), event-based (target date passes or user states hit/missed), or adherence-based (zero workouts logged in a rolling 7-day window). Progression is goal-driven (periodized backward from a target date) only when the active goal has one; otherwise open-ended/adaptive. Goal data model needs an optional target-date field.
- **Tone (resolves "positive/motivational" vs. "realistic" tension):** Protected list — illness, injury, family emergency, travel — is never challenged. Everything else (tired, busy, didn't feel like it) is challengeable: firm and honest about the pattern, always paired with concrete personalized tips to overcome that specific barrier. Not empty encouragement, not a lecture.
- **Progression signal:** Driven by Garmin's own Training Status and Body Battery — explicitly NOT VO2max trend (unreliable for this user: weak knee rules out running, no adequate outdoor bike). Recovery Time was originally planned as a third input but was dropped after building `gpc-sync-garmin-data`: confirmed against the user's live Fenix 6X account that Garmin's Training Readiness/Recovery Time endpoints return empty on every date tried, including actual workout days — a real library/device gap discovered through testing, not a guess. Weak knee also constrains workout suggestions generally (avoid high-impact/knee-stressing exercises). Sleep/HRV-dependent readiness metrics will sometimes have no data (user doesn't always sleep with the watch) — agent must detect missing sleep data and treat that day's readiness metrics as lower-confidence.
- **Storage:** Human-readable data (chronological training log, current-stats snapshot, workout descriptions/rationale) lives as markdown in a folder structure in this repo. Agent-internal-only data (session/auth tokens, parser/config state, Matrix equipment lookup table, actual Garmin-upload workout payloads) lives as JSON/YAML inside the agent, not in repo markdown.
- **Proposed architecture (from the forge session, to be confirmed in Phase 3):** one conversational agent (the "personal trainer" persona, check-ins/tone/judgment) + five deterministic workflows: `sync-garmin-data`, `parse-workout-notes`, `current-stats-snapshot`, `draft-workout-update`, `upload-workout`.

**New capability captured during module planning (not in the original forge session):**

- **Dietary preferences and habit-change tips.** The coach should ask about food likes/dislikes (especially firm dislikes, so it never suggests those) as part of getting to know the user. It should not give full diet plans — just small, sustainable habit-change tips grounded in the user's actual behavior, e.g.: user snacks on candy in the evening → suggest a firm cutoff (no eating after 8pm) with a concrete substitute (a cup of tea when the urge hits), plus an estimated impact framed the same honestly-approximate way as the VO2Max numbers (e.g., "cutting evening snacking could save roughly X/week, which over Z weeks nudges toward your goal — not a guarantee, a nudge"). This is conversational/judgment-driven (fits the existing agent persona, not a new agent or workflow) and reuses the same firm-but-motivational tone rule already locked for missed workouts. Storage question to resolve in Phase 5: dietary preferences (and goals, and constraints like the weak knee) are user-profile data the user will likely want to review/correct themselves — does the existing "human-readable = markdown, agent-only = JSON/YAML" storage split mean profile data should be markdown too, alongside the training log?

**Explicitly open / not yet decided (flagged in forged-idea.md for the build phase):**

- Weather input — named as a requirement from the start, but how it actually changes a recommendation was never pinned down
- Exact formula for the indoor VO2Max estimate from HI/REC watts + distance
- Whether the indoor VO2Max estimate needs an explicit "estimated/trend, not lab-grade" caveat surfaced to the user
- How the "lower-confidence" discount works mechanically when sleep data is missing

## Build Roadmap

Recommended order — build the deterministic plumbing first (where the real technical risk lives) and wrap the conversational layer around it once it's proven:

1. **`gpc-sync-garmin-data`** — foundational; nothing else works without real data, and this is where the riskiest unknown (Garmin auth bootstrap) gets resolved and tested first.
2. **`gpc-parse-workout-notes`** — builds directly on synced data; resolves the indoor VO2Max estimate.
3. **`gpc-current-stats-snapshot`** — aggregates the above two; produces something tangible (the dashboard) to validate early that the data pipeline is right.
4. **`gpc-draft-workout-update`** — the other genuinely complex piece (equipment map, lap-step construction, knee-safe filtering).
5. **`gpc-upload-workout`** — thin final step once a draft exists to upload.
6. **`gpc-agent-coach`** — last; the conversational layer is easiest to build once the deterministic plumbing underneath it is proven to work.

**Next steps:**

1. Build each skill using **Build an Agent (BA)** or **Build a Workflow (BW)** — share this plan document as context
2. When all skills are built, return to **Create Module (CM)** to scaffold the module infrastructure
