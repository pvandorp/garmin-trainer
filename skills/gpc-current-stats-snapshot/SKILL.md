---
name: gpc-current-stats-snapshot
description: Computes the current-stats snapshot and trend dashboard from the training log. Use when the user says "what's my current stats" or "show my dashboard", or as the step after syncing/parsing Garmin data.
---

# gpc-current-stats-snapshot

This skill turns the chronological `{data_folder}/training-log.md` into a "where am I now" view: `{data_folder}/current-stats.md` (current weight, both VO2Max series, sleep-tracking completeness, training frequency) and a self-contained HTML trend dashboard. It's pure local computation — no Garmin call, just aggregating what `gpc-sync-garmin-data` and `gpc-parse-workout-notes` already wrote. Consumed by the Coach every check-in, so data-completeness (how many nights actually have sleep data) is surfaced explicitly, never silently folded into a number that looks more confident than it is.

## Resolution rules

- Bare paths and `{skill-root}` (e.g. `scripts/build_stats.py`) resolve from this skill's installed directory.
- `{project-root}` → the project working directory.
- `gpc-current-stats-snapshot` → the skill directory's basename.

## On Activation

Load `data_folder` from `{project-root}/_bmad/gpc/config.yaml` (fall back to `data`). Run after `gpc-sync-garmin-data` and `gpc-parse-workout-notes` — it only reads what they've already written.

## Snapshot

Run:

```
python3 scripts/build_stats.py --log-path {project-root}/{data_folder}/training-log.md --stats-out {project-root}/{data_folder}/current-stats.md --dashboard-out {project-root}/{data_folder}/dashboard.html
```

Read the JSON result:

- **`"status": "ok"`** — summarize the current stats for the user directly in conversation (don't just point at the file) — weight, both VO2Max readings with their dates, training frequency, and sleep-tracking completeness. If sleep completeness is low, say so plainly rather than letting a readiness-based statement elsewhere sound more certain than the data supports. Mention the dashboard path so the user can open it themselves, and that it has 1D/7D/4W range filters (client-side, no rerun needed) if they want to zoom into a specific window.
- **Any failure** (log file missing, no day entries yet) — report it plainly; it almost always means `gpc-sync-garmin-data` hasn't run yet.
