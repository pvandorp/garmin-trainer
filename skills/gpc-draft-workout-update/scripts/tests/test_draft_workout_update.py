#!/usr/bin/env python3
"""Tests for draft_workout_update.py's pure logic: equipment lookup/fallback,
description formatting, and that the built payload matches the real Garmin
workout schema reverse-engineered from the user's live account (RepeatGroupDTO
wrapping lap.button work+rest steps, step/child-step numbering, category and
exercise-name fields, the knee-safety note always surfacing).
Run with: python3 -m pytest test_draft_workout_update.py
(or plain `python3 test_draft_workout_update.py` for a lightweight self-check).
"""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "draft_workout_update.py"

EQUIPMENT_MAP = {
    "chest_press": {"garmin_category": "SUSPENSION", "garmin_exercise_name": "CHEST_PRESS", "location": "Matrix G7-S11 Converging Chest Press", "confirmed": True},
    "leg_press": {"garmin_category": "SQUAT", "garmin_exercise_name": "LEG_PRESS", "location": "Matrix G7-S70 Leg Press", "confirmed": True, "note": "Don't go below 90 degrees, don't lock out"},
    "elliptical_warmup": {"garmin_category": "ELLIPTICAL", "garmin_exercise_name": "ELLIPTICAL", "location": "Matrix E50 Elliptical", "confirmed": True},
    "stretch_cooldown": {"garmin_category": "WARM_UP", "garmin_exercise_name": "STRETCH_90_90", "location": "Mat area", "confirmed": True},
}


def _load_module():
    spec = importlib.util.spec_from_file_location("draft_workout_update", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_lookup_equipment_found():
    mod = _load_module()
    entry, is_fallback = mod.lookup_equipment("chest_press", EQUIPMENT_MAP)
    assert entry["location"] == "Matrix G7-S11 Converging Chest Press"
    assert is_fallback is False


def test_lookup_equipment_fallback_for_unknown_slug():
    mod = _load_module()
    entry, is_fallback = mod.lookup_equipment("cable_woodchop", EQUIPMENT_MAP)
    assert is_fallback is True
    assert entry["confirmed"] is False
    assert entry["location"] == "Cable woodchop"
    assert entry["garmin_category"] == mod.FALLBACK_CATEGORY


def test_format_description_strength_with_weight():
    mod = _load_module()
    desc = mod.format_description("Matrix G7-S11 Chest Press", sets=3, reps=12, weight_kg=32, cue="Controlled tempo.")
    assert desc == "Matrix G7-S11 Chest Press - 3x12 @ 32kg. Controlled tempo."


def test_format_description_bodyweight():
    mod = _load_module()
    desc = mod.format_description("Mat area", sets=4, reps=None, weight_kg=None, cue="")
    # sets without reps shouldn't trigger the prescription branch
    assert desc == "Mat area."


def test_format_description_bodyweight_with_reps():
    mod = _load_module()
    desc = mod.format_description("Ab Bench", sets=3, reps=15, weight_kg=None, cue="Controlled movement.")
    assert desc == "Ab Bench - 3x15, bodyweight. Controlled movement."


def test_format_description_timed():
    mod = _load_module()
    desc = mod.format_description("Matrix E50 Elliptical", duration_seconds=300, cue="Easy pace to warm up.")
    assert desc == "Matrix E50 Elliptical - 5 min. Easy pace to warm up."


def test_build_exercise_group_uses_lap_button_never_rep_counter():
    mod = _load_module()
    group, entry, is_fallback = mod.build_exercise_group(2, 2, 1, "chest_press", EQUIPMENT_MAP, sets=3, reps=12, weight_kg=32, cue="Don't lock elbows.")
    assert group["type"] == "RepeatGroupDTO"
    assert group["numberOfIterations"] == 3
    work_step, rest_step = group["workoutSteps"]
    assert work_step["endCondition"]["conditionTypeKey"] == "lap.button"
    assert rest_step["endCondition"]["conditionTypeKey"] == "lap.button"
    assert work_step["stepType"]["stepTypeKey"] == "interval"
    assert rest_step["stepType"]["stepTypeKey"] == "rest"
    assert work_step["category"] == "SUSPENSION"
    assert work_step["exerciseName"] == "CHEST_PRESS"
    assert work_step["weightValue"] == 32
    assert "Don't lock elbows." in work_step["description"]


def test_build_exercise_group_surfaces_equipment_map_safety_note():
    mod = _load_module()
    group, _, _ = mod.build_exercise_group(2, 2, 1, "leg_press", EQUIPMENT_MAP, sets=4, reps=12, weight_kg=52, cue="Push through whole foot.")
    work_step = group["workoutSteps"][0]
    assert "Don't go below 90 degrees, don't lock out" in work_step["description"]
    assert "Push through whole foot." in work_step["description"]


def test_build_exercise_group_step_and_child_numbering_matches_observed_schema():
    mod = _load_module()
    group, _, _ = mod.build_exercise_group(2, 2, 1, "chest_press", EQUIPMENT_MAP, sets=3, reps=12, weight_kg=32)
    assert group["stepOrder"] == 2
    assert group["stepId"] == 2
    work_step, rest_step = group["workoutSteps"]
    assert work_step["stepOrder"] == 3 and work_step["stepId"] == 3
    assert rest_step["stepOrder"] == 4 and rest_step["stepId"] == 4
    assert work_step["childStepId"] == rest_step["childStepId"] == 1


def test_build_workout_payload_end_to_end_matches_observed_shape():
    mod = _load_module()
    plan = {
        "workout_name": "Upper Body",
        "sport": "strength_training",
        "warmup": {"exercise": "elliptical_warmup", "duration_seconds": 300, "cue": "Easy pace to warm up"},
        "exercises": [
            {"exercise": "chest_press", "sets": 3, "reps": 12, "weight_kg": 32, "cue": "Don't lock elbows."},
            {"exercise": "leg_press", "sets": 4, "reps": 12, "weight_kg": 52, "cue": "Push through whole foot."},
        ],
        "cooldown": {"exercise": "stretch_cooldown", "duration_seconds": 300, "cue": "Chest, shoulders focus"},
    }
    result = mod.build_workout_payload(plan, EQUIPMENT_MAP)
    workout = result["workout"]
    assert workout["workoutName"] == "Upper Body"
    assert workout["sportType"]["sportTypeKey"] == "strength_training"
    steps = workout["workoutSegments"][0]["workoutSteps"]
    assert len(steps) == 4  # warmup, chest_press group, leg_press group, cooldown
    assert steps[0]["stepType"]["stepTypeKey"] == "warmup"
    assert steps[1]["type"] == "RepeatGroupDTO"
    assert steps[2]["type"] == "RepeatGroupDTO"
    assert steps[3]["stepType"]["stepTypeKey"] == "cooldown"
    # childStepId increments once per exercise group, not per raw step
    assert steps[1]["childStepId"] == 1
    assert steps[2]["childStepId"] == 2
    assert result["unconfirmed_exercises"] == []


def test_build_workout_payload_flags_unconfirmed_fallback_exercises():
    mod = _load_module()
    plan = {
        "workout_name": "Core",
        "exercises": [{"exercise": "cable_woodchop", "sets": 3, "reps": 12, "weight_kg": 27}],
    }
    result = mod.build_workout_payload(plan, EQUIPMENT_MAP)
    assert result["unconfirmed_exercises"] == ["cable_woodchop"]
    work_step = result["workout"]["workoutSegments"][0]["workoutSteps"][0]["workoutSteps"][0]
    assert work_step["description"].startswith("Cable woodchop")


def test_render_workout_markdown_matches_the_json_descriptions():
    mod = _load_module()
    plan = {
        "workout_name": "Upper Body",
        "warmup": {"exercise": "elliptical_warmup", "duration_seconds": 300, "cue": "Easy pace to warm up"},
        "exercises": [{"exercise": "leg_press", "sets": 4, "reps": 12, "weight_kg": 52, "cue": "Push through whole foot."}],
        "cooldown": {"exercise": "stretch_cooldown", "duration_seconds": 300, "cue": "Chest focus"},
    }
    md = mod.render_workout_markdown(plan, EQUIPMENT_MAP)
    assert md.startswith("# Upper Body -- draft")
    assert "## Warmup" in md and "## Exercises" in md and "## Cooldown" in md
    assert "Matrix E50 Elliptical - 5 min. Easy pace to warm up." in md
    assert "1. Matrix G7-S70 Leg Press - 4x12 @ 52kg. Push through whole foot. Don't go below 90 degrees, don't lock out." in md
    assert "lap button" in md.lower()
    assert "Unconfirmed equipment" not in md


def test_render_workout_markdown_flags_unconfirmed_equipment():
    mod = _load_module()
    plan = {
        "workout_name": "Core",
        "exercises": [{"exercise": "cable_woodchop", "sets": 3, "reps": 12, "weight_kg": 27}],
    }
    md = mod.render_workout_markdown(plan, EQUIPMENT_MAP)
    assert "**Unconfirmed equipment (best-guess name, please correct):** cable_woodchop" in md


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    failures = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {t.__name__}: {exc}")
    import sys
    sys.exit(1 if failures else 0)
