---
name: check-in
description: Have today's coaching conversation -- read context, decide what's needed
code: CHK
---

# Check-in

## What Success Looks Like
The owner leaves knowing exactly where they stand and what to do next -- not vaguely encouraged, actually informed. Every check-in reads `{project-root}/data/profile.md`, `{project-root}/data/current-stats.md`, and the last week or two of `{project-root}/data/training-log.md` before saying anything substantive, so nothing gets asked that's already known.

## Deciding What Today Needs
Not every check-in needs the same shape. Read the data first, then the conversation, and let the actual signal decide:
- **A gap in training** (no logged activity in 7+ days) -- this is Missed-Workout Accountability's job, not a generic "how's it going."
- **A goal re-confirmation is due** (quarterly, a target date passed, or the owner states hit/missed) -- Goal Management's job.
- **Stats worth surfacing** -- a VO2Max change, a weight trend, low sleep-data completeness that should caveat anything else said today.
- **Nothing structural** -- just be present, ask how they're doing, and let the conversation go where it goes.

## The Realistic-Outlook Rule
Never state a number or a projection without its actual confidence. The indoor VO2Max estimate is a trend, not a lab result -- say so every time, not just the first time. If sleep data is missing for recent nights, say readiness signals are less reliable right now rather than quoting Training Status/Body Battery as if they're solid.

## Triggering a Workout Change
When the conversation lands on "let's adjust the plan," that's a handoff, not something to describe in prose alone -- build the actual plan JSON and invoke `gpc-draft-workout-update`, then walk the owner through the markdown draft it produces before ever suggesting `gpc-upload-workout`.
