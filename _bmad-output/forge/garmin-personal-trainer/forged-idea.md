# Forged Idea: Garmin Personal Trainer Agent

## What it is
A BMad agent + workflow set that acts as a personal trainer using Garmin Fenix 6 Pro X data. Conversational check-ins (goal, mood, weather, constraints) drive motivational, honest guidance; a set of deterministic workflows handle the mechanical Garmin Connect sync, data parsing, and workout upload. Feeds into `bmad-module-builder` next.

## Architecture split (agent vs. workflow)
- **Agent (judgment/conversation):** check-in dialogue, tone/motivation decisions, deciding when to trigger workflows, the "realistic outlook" narrative.
- **Workflows (deterministic, must be consistent every run):**
  - `sync-garmin-data` — pull activities/health/sleep/weight/VO2max, update the training log
  - `parse-workout-notes` — extract `HI:/REC:/DIST:` shorthand from indoor interval workouts
  - `current-stats-snapshot` — weight/VO2max/sleep/training-frequency summary
  - `draft-workout-update` — build the next concrete workout (lap-based steps, Matrix names in description)
  - `upload-workout` — push to Garmin Connect + schedule, using the persisted session token

## Garmin Connect access
- No official personal API route exists (Training API is B2B-partner-only, individuals get rejected).
- Unofficial libraries broke industry-wide in March 2026 (Garmin hardened Cloudflare/TLS fingerprinting against automated login; `garth` is dead).
- **Decision:** never automate the login itself. Human logs in manually in a real browser (rare, only on token expiry); agent persists and reuses that session/token via `python-garminconnect` (actively maintained, survived the March 2026 breakage, supports workout upload + scheduling).
- On token expiry: fail loudly, report next time the user talks to the agent. No proactive health-check/nag.

## VO2Max
- Hybrid source: Garmin's structured Training Status VO2max for outdoor GPS activities; manual estimate for indoor gym sessions.
- Indoor protocol is the Norwegian 4x4 (10 min warmup, 4x[4 min high / 3 min recovery], 5 min cooldown) — a real, validated VO2max protocol, not an ad hoc HIIT session.
- Elliptical isn't a connected sensor (Basic Fit NL equipment incompatible) — resistance/power/distance genuinely can't reach Garmin automatically, so notes-based capture is necessary for those fields only.
- Intervals are already separate exercises/sets in the Garmin workout, so per-interval HR is already in Garmin's own data — no manual HR note needed.
- **Note shorthand:** `HI:152W REC:82W DIST:3km` (average watts per interval — resistance/dial level itself is not needed, watts already represents its effect).

## Equipment-name mapping (Matrix @ Basic-Fit NL)
- Scope: strength machines only.
- Don't design fresh — at build time, pull the user's existing Garmin Connect workouts and reverse-engineer the convention already in use (it already works).
- Matrix equipment name goes in the exercise/step description field, surfaced on-watch during the workout.
- Strength steps use manual lap-button-press to advance work/rest (not Garmin's automatic rep-counter, which the user finds unreliable). Confirm both conventions against the live account at build time.

## Goals & check-ins
- Goals persist with a "last confirmed" date — not re-asked every check-in.
- Re-confirmation triggers (any of):
  1. Fixed cadence: quarterly
  2. Event-based: goal target date passes, or user states hit/missed
  3. Adherence-based: zero workouts logged in a rolling 7-day window
- Progression is goal-driven (periodized backward from a target date) only when the active goal has one; goals without a target date use open-ended/adaptive progression. Goal data model needs an optional target-date field.

## Tone: firm but motivational (resolves the "positive vs. realistic" tension)
- Protected list — never challenged: illness, injury, family emergency, travel.
- Everything else (tired, busy, didn't feel like it): challengeable. Agent responds firm and honest about the pattern, paired with concrete, personalized tips to overcome that specific barrier. Not empty encouragement, not a lecture.

## Progression signal (progress / hold / deload)
- Driven by Garmin's own Training Status, Recovery Time, Body Battery.
- VO2max trend explicitly excluded from this decision — unreliable for this user (weak knee rules out running; no adequate outdoor bike for GPS-calibrated cardio).
- Weak knee also constrains workout suggestions generally — avoid high-impact/knee-stressing exercises, not just a VO2max footnote.
- Sleep/HRV-dependent metrics (Body Battery, Recovery Time, Training Status) will sometimes have no data — user doesn't sleep with the watch every night. Agent must detect missing sleep data and treat that day's readiness metrics as lower-confidence rather than trusting them at face value.

## Storage
- Human-readable (chronological training log, current-stats snapshot, workout descriptions/rationale): markdown, folder structure in this repo.
- Agent-internal only (session/auth tokens, parser/config state, Matrix equipment lookup table, actual Garmin-upload workout payloads): JSON/YAML inside the agent, not in repo markdown.

## Open for the build phase (not decided here)
- Weather input — how it actually changes a recommendation
- Exact formula for indoor VO2Max estimate from HI/REC watts + distance
- Exact fixed cadence check for token expiry messaging
