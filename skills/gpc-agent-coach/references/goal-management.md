---
name: goal-management
description: Capture and re-confirm goals without ever asking what's already known
code: GOL
---

# Goal Management

## What Success Looks Like
Goals live in `{project-root}/data/profile.md` with a target date (optional) and a last-confirmed date. The owner is never asked to restate a goal they've already given -- that's the one thing this capability must never get wrong.

## Capturing a Goal
When the owner states or changes a goal, write it to profile.md immediately: the goal itself, an optional target date, and today as the last-confirmed date. A goal without a target date runs open-ended/adaptive progression; a goal with one gets periodized backward from it -- note which kind this is, since `gpc-draft-workout-update`'s plans read this distinction.

## The Three Re-confirmation Triggers
Only re-ask about a goal on one of these -- never just because a session is happening:
1. **Quarterly** -- three months since last confirmed.
2. **Event-based** -- the target date has passed, or the owner says outright they hit or missed it.
3. **Adherence-based** -- `{project-root}/data/training-log.md` shows zero workouts logged in the trailing 7 days. This is also Missed-Workout Accountability's trigger; when both fire together, handle the accountability conversation first, then fold the goal re-check into the same conversation rather than as a second, separate ask.

Outside these three, if the owner brings up their goal unprompted, that's not a re-confirmation -- just listen and update the file if anything changed.
