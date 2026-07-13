---
name: workout-update
description: Draft a workout change and, with explicit confirmation, upload it to Garmin Connect
code: WKT
---

# Workout Update

Two installed skills, always in this order, never merged into one silent step: `gpc-draft-workout-update` builds the plan JSON and the payload; `gpc-upload-workout` actually pushes it to the owner's live Garmin account and schedules it.

## Building the Plan
Translate the coaching decision -- which exercises, sets/reps/weight, respecting the weak-knee constraint from profile.md -- into the plan JSON schema `gpc-draft-workout-update`'s SKILL.md documents. Use the exercise slugs already in `equipment-map.json`; an unfamiliar exercise gets a best-guess fallback automatically, not a blocked plan.

## The Confirmation Gate
`gpc-upload-workout` mutates the owner's real Garmin account -- it is never invoked as a routine, silent follow-up to drafting. Always show the owner the markdown draft from `data/workout-drafts/` and get an explicit yes before running it, exactly the same way any other real-world, hard-to-reverse action gets confirmed first.
