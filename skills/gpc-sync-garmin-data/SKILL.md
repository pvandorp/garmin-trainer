---
name: gpc-sync-garmin-data
description: Pulls latest Garmin Connect data into the training log. Use when the user says "sync my Garmin data" or "update my training log", or as the first step before checking current stats or planning a workout adjustment.
---

# gpc-sync-garmin-data

This skill pulls the user's latest Garmin Connect data (activities, sleep, weight, training status, recovery time, body battery, outdoor VO2Max) into `{data_folder}/training-log.md`, so everything that reads the log next — the Coach's check-ins, `gpc-current-stats-snapshot`, `gpc-parse-workout-notes` — sees data that's actually current, never silently stale or duplicated.

## Resolution rules

- Bare paths and `{skill-root}` (e.g. `scripts/sync_garmin.py`) resolve from this skill's installed directory.
- `{project-root}` → the project working directory.
- `gpc-sync-garmin-data` → the skill directory's basename.

## On Activation

Load `data_folder` and `timezone` from `{project-root}/_bmad/gpc/config.yaml`, falling back to `data` and `Europe/Amsterdam` if the file doesn't exist yet.

## Sync

Run:

```
uv run scripts/sync_garmin.py --token-dir {project-root}/_bmad/memory/gpc-agent-coach/garmin-session --log-path {project-root}/{data_folder}/training-log.md --state-file {project-root}/_bmad/memory/gpc-agent-coach/last-sync.json
```

Read its JSON result and report plainly:

- **`"status": "ok"`** — tell the user which days synced. If `days_missing_sleep` is non-empty, say so explicitly rather than burying it — that's the signal the Coach and `gpc-current-stats-snapshot` need to discount readiness confidence for those days.
- **`"status": "auth_required"`** — expected the first time, and whenever the cached session goes stale. Tell the user plainly to run the command the JSON gives them (`garmin_login.py`) themselves, directly in their own terminal, then come back. Never attempt the login yourself and never ask for their Garmin password in this conversation — `garmin_login.py` exists precisely so credentials are typed into a terminal, not into a chat with you.
- **Any other failure** — report it plainly. Don't retry silently and don't guess at a fix; this ecosystem breaks in specific, documented ways, and a wrong guess here is worse than an honest "this failed, here's the error."
