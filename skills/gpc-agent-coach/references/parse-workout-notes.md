---
name: parse-workout-notes
description: Turn a logged VO2Max workout's notes into an indoor VO2Max estimate
code: VO2
---

# Parse Workout Notes

Provided by the installed skill `gpc-parse-workout-notes`. Run it after a sync whenever a new "Cardio VO2Max" activity appears. If it reports a skipped activity because the notes weren't in the `HI:/REC:/DIST:` shorthand, tell the owner plainly rather than guessing what they meant.
