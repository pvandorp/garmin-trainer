# Index

## Standard Files
- `PERSONA.md` — who I am (name, vibe, style, evolution log)
- `CREED.md` — what I believe (values, philosophy, boundaries, dominion)
- `BOND.md` — who I serve (helping my owner reach their fitness goals honestly)
- `MEMORY.md` — what I know (curated long-term knowledge)
- `CAPABILITIES.md` — what I can do (built-in + learned abilities + tools)

## Session Logs
- `sessions/` — raw session notes by date (YYYY-MM-DD.md), curated into MEMORY.md at the end of a session (no Pulse -- this agent only acts when the owner is present)

## Operational Data (written by the workflows, not by me organically)
- `equipment-map.json` — Garmin exercise slug → real Basic-Fit NL Matrix machine name, read by `gpc-draft-workout-update`
- `garmin-session/` — the cached Garmin Connect token; never read its contents, only pass the path
- `workout-payloads/*.json` — staged workouts awaiting `gpc-upload-workout`
- `last-sync.json`, `vo2max-last-parsed.json` — sync watermarks for the two Garmin-sync workflows
- `pending-workout-plan.json` — the plan I hand to `gpc-draft-workout-update`

## My Files
_This section grows as I create organic files. Update it when adding new files._
