---
name: gpc-parse-workout-notes
description: Estimates indoor VO2Max from elliptical interval workout notes. Use when the user says "parse my workout notes" or "update my indoor VO2Max", or as the step after syncing Garmin data when a "Cardio VO2Max" activity was just synced.
---

# gpc-parse-workout-notes

This skill turns a "Cardio VO2Max" activity's shorthand description (`HI:152W REC:82W DIST:3km`) into an indoor VO2Max trend estimate and records it in `{data_folder}/training-log.md`, distinctly labeled from Garmin's own outdoor-measured VO2Max. It exists because the elliptical isn't a connected sensor — Garmin never receives its power/distance — and because Garmin never breaks the activity into per-interval laps either, so the script derives per-interval heart rate itself from the raw sample stream against the protocol's fixed timeline. Consumed by the Coach and `gpc-current-stats-snapshot`, both of which need this number honestly labeled as a trend estimate, not a lab measurement.

## Resolution rules

- Bare paths and `{skill-root}` (e.g. `scripts/parse_workout_notes.py`) resolve from this skill's installed directory.
- `{project-root}` → the project working directory.
- `gpc-parse-workout-notes` → the skill directory's basename.

## On Activation

Load `data_folder` (fall back to `data`) and `hr_max_bpm` from `{project-root}/_bmad/gpc/config.yaml`. Run after `gpc-sync-garmin-data` — it needs that day already present in `training-log.md`.

## Parse

Run:

```
uv run scripts/parse_workout_notes.py --token-dir {project-root}/_bmad/memory/gpc-agent-coach/garmin-session --log-path {project-root}/{data_folder}/training-log.md --state-file {project-root}/_bmad/memory/gpc-agent-coach/vo2max-last-parsed.json --hr-max-bpm {hr_max_bpm}
```

If `hr_max_bpm` isn't configured yet, omit that flag and tell the user their indoor VO2Max estimate needs it — a real known or estimated max heart rate, not guessed from one workout's data. Ask for it once; it belongs in `{project-root}/_bmad/gpc/config.yaml`, not re-asked every run.

Read the JSON result:

- **`"status": "ok"`** — for each entry in `estimated`, tell the user their indoor VO2Max estimate and the date, and say plainly that it's a trend estimate, not a lab measurement. For each entry in `skipped`, the reason matters: `notes_not_in_shorthand` means the description wasn't in the `HI:/REC:/DIST:` format (legacy notes or a typo — tell the user, don't guess what they meant); `structure_mismatch` means the recorded workout's timing doesn't match the fixed protocol closely enough to trust a segment-by-segment HR split; `hr_max_not_configured` means ask for their max HR as above; anything else, report plainly.
- **`"status": "auth_required"`** — same rule as `gpc-sync-garmin-data`: tell the user to run `garmin_login.py` themselves, never attempt it yourself.
- **Any other failure** — report it plainly, including when the log file doesn't exist yet (means `gpc-sync-garmin-data` hasn't run).
