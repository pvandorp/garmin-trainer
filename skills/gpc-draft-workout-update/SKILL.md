---
name: gpc-draft-workout-update
description: Builds a Garmin-schema workout payload from a coaching decision, ready to upload. Use when the user says "update my workout" or "plan my next session", or when the Coach has decided on a workout change and needs it staged for gpc-upload-workout.
---

# gpc-draft-workout-update

This skill turns a coaching decision — which exercises, sets/reps/weight, in what order — into the exact nested JSON shape Garmin Connect expects for a workout, staged in `{project-root}/_bmad/memory/gpc-agent-coach/workout-payloads/` for `gpc-upload-workout`, alongside a human-readable markdown version in `{data_folder}/workout-drafts/` for the user to actually review before anything goes near their watch. The shape (lap-button-advance steps, never Garmin's auto rep-counter; the real Matrix machine name and prescription in the step description; Garmin's own generic exercise taxonomy alongside it) was reverse-engineered from the user's actual live Garmin workouts, not designed from scratch. The consumer is `gpc-upload-workout` (the JSON) and the user (the markdown) — both need the same description text, which is why one function builds it and both outputs read from it, rather than two renderers that could drift apart.

## Resolution rules

- Bare paths and `{skill-root}` (e.g. `scripts/draft_workout_update.py`) resolve from this skill's installed directory.
- `{project-root}` → the project working directory.
- `gpc-draft-workout-update` → the skill directory's basename.

## On Activation

Load `data_folder` from `{project-root}/_bmad/gpc/config.yaml` (fall back to `data`). The equipment map lives at `{project-root}/_bmad/memory/gpc-agent-coach/equipment-map.json` — it already has the user's real Basic-Fit NL Matrix machine names for every exercise seen in their existing workouts. Don't recreate it; extend it.

## Draft

The judgment call — which exercises, what progression, respecting the weak-knee constraint — happens before this step, in conversation. Once decided, write it as a plan JSON to `{project-root}/_bmad/memory/gpc-agent-coach/pending-workout-plan.json`:

```json
{
  "workout_name": "Upper Body",
  "sport": "strength_training",
  "warmup": {"exercise": "elliptical_warmup", "duration_seconds": 300, "cue": "Easy pace to warm up"},
  "exercises": [
    {"exercise": "chest_press", "sets": 3, "reps": 12, "weight_kg": 34, "cue": "Progressed from 32kg", "rest_seconds": 10}
  ],
  "cooldown": {"exercise": "stretch_cooldown", "duration_seconds": 300, "cue": "Chest, shoulders, upper back focus"}
}
```

`exercise` is a slug key into `equipment-map.json` (e.g. `chest_press`, `leg_press` — see the file for the full list already seeded from the user's real workouts). `weight_kg` and `rest_seconds` are optional; omit `sets`/`reps` entirely for a bodyweight-timed exercise. Then run:

```
python3 scripts/draft_workout_update.py --plan {project-root}/_bmad/memory/gpc-agent-coach/pending-workout-plan.json --equipment-map {project-root}/_bmad/memory/gpc-agent-coach/equipment-map.json --payload-out {project-root}/_bmad/memory/gpc-agent-coach/workout-payloads/<descriptive-name>.json --markdown-out {project-root}/{data_folder}/workout-drafts/<descriptive-name>.md
```

Read the JSON result:

- **`"status": "ok"`** — point the user at `markdown_path` and ask them to review it before anything goes near the watch; don't just say the workout is staged. If `unconfirmed_exercises` is non-empty, say so plainly (it's also called out inline in the markdown): those exercises got a best-guess generic name because they weren't in the equipment map yet, and `equipment-map.json` now has an unconfirmed placeholder entry for each — ask the user what the real machine is next time it's natural, so the map improves instead of accumulating silent guesses.
- **Any failure** (plan file missing, malformed plan) — report it plainly; don't guess at what the plan meant.
