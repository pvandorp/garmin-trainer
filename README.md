# Garmin Personal Coach

A personal-trainer agent for Claude Code, built around a Garmin Fenix 6 Pro X and real Garmin Connect data. It holds honest, motivational check-ins, tracks goals and dietary habits, and writes updated workouts back to Garmin Connect so they actually reach the watch.

## What it does

- **Talk to your Coach** — a conversational personal trainer that remembers your goals, your physical constraints, and your dietary preferences across sessions. Firm about a missed workout unless the reason is genuinely out of your hands (illness, injury, family emergency, travel); always paired with a concrete next step, never empty encouragement.
- **Sync Garmin data** — pulls activities, sleep, weight, training status, body battery, and VO2Max into a plain-markdown training log.
- **Indoor VO2Max estimate** — indoor gym work doesn't reach Garmin's own VO2Max algorithm, so the Coach estimates it from a validated interval protocol and your logged workout notes, clearly labeled as a trend estimate, not a lab measurement.
- **Current stats & dashboard** — a "where am I now" snapshot plus a self-contained HTML dashboard with 1-day/7-day/4-week trend views.
- **Workout updates** — drafts a real workout change (using your actual gym equipment's names, not Garmin's generic ones), shows you a markdown copy to review, and — only with your explicit confirmation — uploads and schedules it on Garmin Connect so it syncs to your watch.

## Honesty over hype

Every number the Coach gives you carries its actual confidence: an indoor VO2Max estimate is always labeled as a trend, not a lab result; a readiness signal is flagged as lower-confidence on a night your watch wasn't worn. Encouragement isn't empty — a missed week gets a straightforward, non-judgmental read plus a concrete idea for getting back on track, never a lecture and never a shrug.

## Install and first-time setup

This is a direct-source BMad module — no marketplace submission needed. Four steps, in order, the first time you set this up in a project:

1. **Install the skill files.** From any project where you want to use it, point `--custom-source` at the root of this repo (not the `skills` subfolder — bmad-method looks for `.claude-plugin/marketplace.json` at the repo root to discover the module):
   ```
   npx bmad-method install --custom-source https://github.com/pvandorp/garmin-trainer --tools claude-code --yes
   ```
   (or a local path to this repo's root, e.g. `/path/to/this/repo`, if you're working from a clone).
2. **Run the setup skill.** In that project, say "install gpc module" or "setup Garmin Personal Coach." This is what `gpc-setup` is for — it asks for your timezone, units, where the training log should live, and your max heart rate, writes that into the project's config, and registers all six capabilities so the help system knows about them. It never touches Garmin at all.
3. **Garmin login (manual, once).** Run this yourself, directly in your own terminal — never through a conversation with the Coach:
   ```
   uv run .claude/skills/gpc-sync-garmin-data/scripts/garmin_login.py --token-dir <project-root>/_bmad/memory/gpc-agent-coach/garmin-session
   ```
   This is the only time you'll type your Garmin password — the session is cached from then on.
4. **Talk to your Coach.** That first conversation is First Breath: it introduces itself, learns your goal, your physical constraints, your food preferences, and how firm you want it to be about missed workouts.

## What's under the hood

| Skill | Role |
| --- | --- |
| `gpc-agent-coach` | The conversational persona — the only thing you talk to directly |
| `gpc-sync-garmin-data` | Pulls Garmin Connect data into the training log |
| `gpc-parse-workout-notes` | Estimates indoor VO2Max from workout notes |
| `gpc-current-stats-snapshot` | Current-stats view and trend dashboard |
| `gpc-draft-workout-update` | Builds a workout change, staged for review |
| `gpc-upload-workout` | Pushes a confirmed workout to Garmin Connect |
| `gpc-setup` | Module installer and configuration |

Built from a hardened design session and validated against a live Garmin account throughout — see `skills/reports/garmin-personal-trainer-module-plan.md` for the full design rationale.
