#!/usr/bin/env python3
"""Tests for upload_workout.py's orchestration logic (upload_and_schedule),
using a fake Garmin client -- this workflow is the one skill that mutates a
live account, so it must never be exercised against a real one in a test.
The fake client stands in for python-garminconnect's interface: real network
behavior isn't under test here, only that this script calls the right
methods in the right order and reports the right status for each outcome.
Run with: python3 -m pytest test_upload_workout.py
(or plain `python3 test_upload_workout.py` for a lightweight self-check).
"""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "upload_workout.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("upload_workout", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeClient:
    def __init__(self, upload_response=None, upload_raises=None, schedule_raises=None):
        self.upload_response = upload_response or {"workoutId": 42}
        self.upload_raises = upload_raises
        self.schedule_raises = schedule_raises
        self.upload_calls = []
        self.schedule_calls = []

    def upload_workout(self, payload):
        self.upload_calls.append(payload)
        if self.upload_raises:
            raise self.upload_raises
        return self.upload_response

    def schedule_workout(self, workout_id, date_str):
        self.schedule_calls.append((workout_id, date_str))
        if self.schedule_raises:
            raise self.schedule_raises


def test_upload_and_schedule_success():
    mod = _load_module()
    client = FakeClient(upload_response={"workoutId": 42})
    result = mod.upload_and_schedule(client, {"workoutName": "Upper Body"}, "2026-07-20")
    assert result == {"status": "ok", "workout_id": 42, "scheduled_date": "2026-07-20"}
    assert client.upload_calls == [{"workoutName": "Upper Body"}]
    assert client.schedule_calls == [(42, "2026-07-20")]


def test_upload_without_schedule_date_skips_scheduling():
    mod = _load_module()
    client = FakeClient(upload_response={"workoutId": 7})
    result = mod.upload_and_schedule(client, {"workoutName": "Core"}, None)
    assert result == {"status": "ok", "workout_id": 7, "scheduled_date": None}
    assert client.schedule_calls == []


def test_upload_missing_workout_id_is_an_error():
    mod = _load_module()
    client = FakeClient(upload_response={"someOtherField": True})
    result = mod.upload_and_schedule(client, {}, "2026-07-20")
    assert result["status"] == "error"
    assert "workoutId" in result["message"]


def test_schedule_failure_after_successful_upload_is_reported_as_partial():
    mod = _load_module()
    client = FakeClient(upload_response={"workoutId": 42}, schedule_raises=RuntimeError("date conflict"))
    result = mod.upload_and_schedule(client, {}, "2026-07-20")
    assert result["status"] == "partial"
    assert result["workout_id"] == 42
    assert result["scheduled_date"] is None
    assert "date conflict" in result["message"]
    assert "42" in result["message"]  # the workout ID is surfaced so the user/agent can act on the half-state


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
