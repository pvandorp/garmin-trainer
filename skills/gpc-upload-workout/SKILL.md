---
name: gpc-upload-workout
description: Uploads a staged workout payload to Garmin Connect and schedules it. Use when the user says "upload my workout" or "send this to my watch", or after gpc-draft-workout-update has staged a payload and the user has agreed to send it.
---

# gpc-upload-workout

This skill pushes a staged workout payload (from `gpc-draft-workout-update`) to the user's real Garmin Connect account and schedules it, so it actually syncs to their watch. This is the one workflow in the module that mutates a live account rather than just reading data or writing local files — confirm with the user before running it for a specific workout; don't treat it as a routine, silent step the way the other workflows are.

## Resolution rules

- Bare paths and `{skill-root}` (e.g. `scripts/upload_workout.py`) resolve from this skill's installed directory.
- `{project-root}` → the project working directory.
- `gpc-upload-workout` → the skill directory's basename.

## Upload

Confirm with the user which staged payload (in `{project-root}/_bmad/memory/gpc-agent-coach/workout-payloads/`) and what date to schedule it for, then run:

```
uv run scripts/upload_workout.py --token-dir {project-root}/_bmad/memory/gpc-agent-coach/garmin-session --payload <payload-path> --schedule-date <YYYY-MM-DD>
```

Omit `--schedule-date` to upload without scheduling, if the user just wants it saved in Garmin Connect for now.

Read the JSON result:

- **`"status": "ok"`** — confirm the workout ID and scheduled date back to the user plainly.
- **`"status": "partial"`** — the workout uploaded but scheduling failed. Say exactly that: it exists in Garmin Connect but isn't on the calendar yet. Pass along the workout ID and the failure reason; don't imply it fully succeeded or fully failed.
- **`"status": "auth_required"`** — same rule as every other workflow in this module: tell the user to run `garmin_login.py` themselves, directly in their own terminal, never through you.
- **Any other failure** — report it plainly, including the exact error. Don't retry silently.
