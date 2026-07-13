#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# ///
"""draft_workout_update -- deterministically build a Garmin-schema workout
payload from a coaching decision, ready for gpc-upload-workout.

Given a plan (which exercises, in what order, with what sets/reps/weight --
a judgment call made upstream by the Coach) and the equipment map (Garmin
exercise taxonomy -> the real Basic-Fit NL Matrix machine name/location,
reverse-engineered from the user's live account), this constructs the exact
nested JSON shape python-garminconnect's upload_workout() expects: strength
steps wrapped in a RepeatGroupDTO with a lap.button end condition (never
Garmin's auto rep-counter), the real machine name and set/rep/weight
prescription in the step description, warmup/cooldown as plain timed steps.

The same plan + the same equipment map always produce the exact same
payload shape -- that consistency is the point of this being a script
rather than left to per-conversation generation.

Pure stdlib, no network -- this only writes a staged payload file; it never
talks to Garmin (that's gpc-upload-workout's job).

Usage:
  python3 scripts/draft_workout_update.py --plan FILE --equipment-map FILE --payload-out FILE
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DEFAULT_REST_SECONDS = 10.0
FALLBACK_CATEGORY = "STRENGTH_TRAINING"


# --------------------------------------------------------------------------
# Pure logic -- fully unit-testable, no I/O.
# --------------------------------------------------------------------------


def humanize_slug(slug: str) -> str:
    return slug.replace("_", " ").strip().capitalize()


def lookup_equipment(slug: str, equipment_map: dict):
    """Returns (entry_dict, is_fallback). A missing slug gets a best-guess
    entry -- Garmin's generic category, a humanized name as the location --
    rather than blocking the whole workout on one unknown exercise."""
    if slug in equipment_map:
        return equipment_map[slug], False
    return {
        "garmin_category": FALLBACK_CATEGORY,
        "garmin_exercise_name": "",
        "location": humanize_slug(slug),
        "confirmed": False,
    }, True


def format_description(location: str, sets=None, reps=None, weight_kg=None, duration_seconds=None, cue: str = "") -> str:
    parts = [location]
    if sets and reps:
        prescription = f"{sets}x{reps}"
        if weight_kg:
            prescription += f" @ {weight_kg:g}kg"
        else:
            prescription += ", bodyweight"
        parts[0] = f"{location} - {prescription}"
    elif duration_seconds:
        minutes = duration_seconds / 60
        parts[0] = f"{location} - {minutes:g} min"
    if cue:
        parts.append(cue)
    return ". ".join(p.rstrip(".") for p in parts if p) + "."


def _executable_step(step_order, step_id, step_type_key, description, end_condition_key, end_condition_value,
                      category=None, exercise_name=None, weight_kg=None, child_step_id=None):
    step = {
        "type": "ExecutableStepDTO",
        "stepId": step_id,
        "stepOrder": step_order,
        "stepType": {"stepTypeKey": step_type_key},
        "childStepId": child_step_id,
        "description": description,
        "endCondition": {"conditionTypeKey": end_condition_key},
        "endConditionValue": end_condition_value,
        "targetType": {"workoutTargetTypeKey": "no.target"},
        "category": category,
        "exerciseName": exercise_name,
    }
    if weight_kg is not None:
        step["weightValue"] = weight_kg
        step["weightUnit"] = {"unitKey": "kilogram"}
    return step


def _combine_cue(entry: dict, cue: str) -> str:
    """The equipment map's own safety note (e.g. a knee caution) always
    surfaces, regardless of whether the plan's cue mentions it -- this is
    the one place the knee-safety constraint is self-enforcing rather than
    resting entirely on the Coach remembering to repeat it."""
    note = entry.get("note", "")
    return " ".join(p for p in [cue, note] if p)


def build_timed_step(step_order, step_id, step_type_key, slug, equipment_map, duration_seconds, cue=""):
    """Warmup/cooldown: a plain timed step, not wrapped in a repeat group."""
    entry, is_fallback = lookup_equipment(slug, equipment_map)
    description = format_description(entry["location"], duration_seconds=duration_seconds, cue=_combine_cue(entry, cue))
    step = _executable_step(
        step_order, step_id, step_type_key, description, "time", float(duration_seconds),
        category=entry["garmin_category"] or None, exercise_name=entry["garmin_exercise_name"] or None,
    )
    return step, entry, is_fallback


def build_exercise_group(step_order, step_id, child_step_id, slug, equipment_map, sets, reps, weight_kg=None,
                          cue="", rest_seconds=DEFAULT_REST_SECONDS):
    """One strength exercise: a RepeatGroupDTO wrapping a lap.button-ended
    work step and a lap.button-ended rest step, repeated `sets` times --
    never Garmin's auto rep-counter, per the locked convention."""
    entry, is_fallback = lookup_equipment(slug, equipment_map)
    description = format_description(entry["location"], sets=sets, reps=reps, weight_kg=weight_kg, cue=_combine_cue(entry, cue))

    work_step = _executable_step(
        step_order + 1, step_id + 1, "interval", description, "lap.button", float(reps),
        category=entry["garmin_category"] or None, exercise_name=entry["garmin_exercise_name"] or None,
        weight_kg=weight_kg, child_step_id=child_step_id,
    )
    rest_step = _executable_step(
        step_order + 2, step_id + 2, "rest", None, "lap.button", rest_seconds, child_step_id=child_step_id,
    )
    group = {
        "type": "RepeatGroupDTO",
        "stepId": step_id,
        "stepOrder": step_order,
        "stepType": {"stepTypeKey": "repeat"},
        "childStepId": child_step_id,
        "numberOfIterations": sets,
        "workoutSteps": [work_step, rest_step],
        "endCondition": {"conditionTypeKey": "iterations"},
        "endConditionValue": float(sets),
        "skipLastRestStep": False,
        "smartRepeat": False,
    }
    return group, entry, is_fallback


def build_workout_payload(plan: dict, equipment_map: dict) -> dict:
    """plan: {"workout_name": str, "sport": str,
    "warmup": {"exercise": slug, "duration_seconds": n, "cue": str} | None,
    "exercises": [{"exercise": slug, "sets": n, "reps": n, "weight_kg": n|None, "cue": str, "rest_seconds": n|None}, ...],
    "cooldown": {"exercise": slug, "duration_seconds": n, "cue": str} | None}

    Returns {"workout": <Garmin-schema dict>, "unconfirmed_exercises": [slug, ...]}.
    The same plan + the same equipment map always produce the same shape."""
    step_order, step_id, child_step_id = 1, 1, 1
    workout_steps = []
    unconfirmed = []

    warmup = plan.get("warmup")
    if warmup:
        step, _, is_fallback = build_timed_step(
            step_order, step_id, "warmup", warmup["exercise"], equipment_map,
            warmup["duration_seconds"], warmup.get("cue", ""),
        )
        workout_steps.append(step)
        if is_fallback:
            unconfirmed.append(warmup["exercise"])
        step_order += 1
        step_id += 1

    for exercise in plan.get("exercises", []):
        group, _, is_fallback = build_exercise_group(
            step_order, step_id, child_step_id, exercise["exercise"], equipment_map,
            exercise["sets"], exercise["reps"], exercise.get("weight_kg"),
            exercise.get("cue", ""), exercise.get("rest_seconds", DEFAULT_REST_SECONDS),
        )
        workout_steps.append(group)
        if is_fallback:
            unconfirmed.append(exercise["exercise"])
        step_order += 3  # the group step itself + its two children
        step_id += 3
        child_step_id += 1

    cooldown = plan.get("cooldown")
    if cooldown:
        step, _, is_fallback = build_timed_step(
            step_order, step_id, "cooldown", cooldown["exercise"], equipment_map,
            cooldown["duration_seconds"], cooldown.get("cue", ""),
        )
        workout_steps.append(step)
        if is_fallback:
            unconfirmed.append(cooldown["exercise"])

    workout = {
        "workoutName": plan["workout_name"],
        "description": ", ".join(
            humanize_slug(e["exercise"]) for e in plan.get("exercises", [])
        ),
        "sportType": {"sportTypeKey": plan.get("sport", "strength_training")},
        "workoutSegments": [{
            "segmentOrder": 1,
            "sportType": {"sportTypeKey": plan.get("sport", "strength_training")},
            "workoutSteps": workout_steps,
        }],
    }
    return {"workout": workout, "unconfirmed_exercises": unconfirmed}


def render_workout_markdown(plan: dict, equipment_map: dict) -> str:
    """The human-readable review doc -- same descriptions as the JSON payload
    (built through the same lookup/format functions), so there's one source
    of truth for what a step says, not two renderers that can drift apart."""
    lines = [f"# {plan['workout_name']} -- draft", ""]
    unconfirmed = []

    warmup = plan.get("warmup")
    if warmup:
        entry, is_fallback = lookup_equipment(warmup["exercise"], equipment_map)
        desc = format_description(entry["location"], duration_seconds=warmup["duration_seconds"], cue=_combine_cue(entry, warmup.get("cue", "")))
        lines += ["## Warmup", f"- {desc}", ""]
        if is_fallback:
            unconfirmed.append(warmup["exercise"])

    exercises = plan.get("exercises", [])
    if exercises:
        lines.append("## Exercises")
        for i, exercise in enumerate(exercises, 1):
            entry, is_fallback = lookup_equipment(exercise["exercise"], equipment_map)
            desc = format_description(
                entry["location"], sets=exercise.get("sets"), reps=exercise.get("reps"),
                weight_kg=exercise.get("weight_kg"), cue=_combine_cue(entry, exercise.get("cue", "")),
            )
            lines.append(f"{i}. {desc}")
            if is_fallback:
                unconfirmed.append(exercise["exercise"])
        lines.append("")

    cooldown = plan.get("cooldown")
    if cooldown:
        entry, is_fallback = lookup_equipment(cooldown["exercise"], equipment_map)
        desc = format_description(entry["location"], duration_seconds=cooldown["duration_seconds"], cue=_combine_cue(entry, cooldown.get("cue", "")))
        lines += ["## Cooldown", f"- {desc}", ""]
        if is_fallback:
            unconfirmed.append(cooldown["exercise"])

    lines.append("---")
    lines.append("Rest between sets: press the lap button when ready for the next set (not an automatic timer).")
    if unconfirmed:
        lines.append("")
        lines.append(f"**Unconfirmed equipment (best-guess name, please correct):** {', '.join(unconfirmed)}")

    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# CLI wrapper -- I/O only.
# --------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan", required=True, help="Path to the coaching-decision plan JSON.")
    parser.add_argument("--equipment-map", required=True, help="Path to equipment-map.json.")
    parser.add_argument("--payload-out", required=True, help="Path to write the staged workout payload JSON.")
    parser.add_argument("--markdown-out", required=True, help="Path to write the human-readable review doc.")
    args = parser.parse_args()

    plan_path = Path(args.plan)
    if not plan_path.exists():
        print(json.dumps({"status": "error", "message": f"{args.plan} not found."}))
        return 1
    equipment_map_path = Path(args.equipment_map)
    equipment_map = json.loads(equipment_map_path.read_text()) if equipment_map_path.exists() else {}

    plan = json.loads(plan_path.read_text())
    result = build_workout_payload(plan, equipment_map)

    payload_out = Path(args.payload_out)
    payload_out.parent.mkdir(parents=True, exist_ok=True)
    payload_out.write_text(json.dumps(result["workout"], indent=2))

    markdown_out = Path(args.markdown_out)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.write_text(render_workout_markdown(plan, equipment_map))

    if result["unconfirmed_exercises"]:
        for slug in result["unconfirmed_exercises"]:
            equipment_map.setdefault(slug, lookup_equipment(slug, {})[0])
        equipment_map_path.parent.mkdir(parents=True, exist_ok=True)
        equipment_map_path.write_text(json.dumps(equipment_map, indent=2))

    print(json.dumps({
        "status": "ok",
        "payload_path": str(payload_out),
        "markdown_path": str(markdown_out),
        "unconfirmed_exercises": result["unconfirmed_exercises"],
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
