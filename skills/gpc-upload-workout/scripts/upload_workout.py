#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["garminconnect>=0.2.0"]
# ///
"""upload_workout -- push a staged workout payload to Garmin Connect and
schedule it, using the persisted session.

This is the one skill in the module that actually mutates the user's live
Garmin account -- it creates a real workout they'll see in Garmin Connect
and, on their watch. Confirm with the user before running this for real;
it is not a read-only or purely-local step like the other four workflows.

Never handles Garmin credentials -- same silent, token-only login as
sync_garmin.py and parse_workout_notes.py. Fails the same way if the cache
is missing or invalid: no prompt, no retry, report it and let the user run
garmin_login.py themselves.

Usage:
  uv run scripts/upload_workout.py --token-dir DIR --payload FILE --schedule-date YYYY-MM-DD
  uv run scripts/upload_workout.py --token-dir DIR --payload FILE   # upload without scheduling
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


# --------------------------------------------------------------------------
# Pure orchestration -- takes an already-authenticated client as a
# dependency, so this is fully testable with a fake client and no network.
# --------------------------------------------------------------------------


def upload_and_schedule(client, payload: dict, schedule_date: str | None) -> dict:
    upload_result = client.upload_workout(payload)
    workout_id = upload_result.get("workoutId")
    if workout_id is None:
        return {"status": "error", "message": "Upload call succeeded but returned no workoutId.", "raw": upload_result}

    if not schedule_date:
        return {"status": "ok", "workout_id": workout_id, "scheduled_date": None}

    try:
        client.schedule_workout(workout_id, schedule_date)
    except Exception as exc:  # noqa: BLE001
        # Uploaded but not scheduled is a confusing half-state -- surface it
        # explicitly rather than reporting either full success or full failure.
        return {
            "status": "partial",
            "workout_id": workout_id,
            "scheduled_date": None,
            "message": (
                f"Uploaded (workout ID {workout_id}) but scheduling for {schedule_date} failed: {exc}. "
                "The workout exists in Garmin Connect but isn't on the calendar -- schedule it manually "
                "in the app, or retry with the same workout ID."
            ),
        }

    return {"status": "ok", "workout_id": workout_id, "scheduled_date": schedule_date}


# --------------------------------------------------------------------------
# CLI wrapper -- I/O and the real (impure) Garmin client.
# --------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--token-dir", required=True, help="Directory holding the cached Garmin session token.")
    parser.add_argument("--payload", required=True, help="Path to the staged workout payload JSON.")
    parser.add_argument("--schedule-date", help="YYYY-MM-DD to schedule the workout for. Omit to upload without scheduling.")
    args = parser.parse_args()

    payload_path = Path(args.payload)
    if not payload_path.exists():
        print(json.dumps({"status": "error", "message": f"{args.payload} not found."}))
        return 1
    payload = json.loads(payload_path.read_text())

    try:
        from garminconnect import Garmin
    except ImportError:
        print(json.dumps({"status": "error", "message": "garminconnect package not installed"}))
        return 1

    try:
        client = Garmin(email="", password="")
        client.login(args.token_dir)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({
            "status": "auth_required",
            "message": f"Garmin session missing or expired. Run: uv run ../gpc-sync-garmin-data/scripts/garmin_login.py --token-dir {args.token_dir}",
            "error": str(exc),
        }))
        return 1

    try:
        result = upload_and_schedule(client, payload, args.schedule_date)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"status": "error", "message": f"Upload failed: {exc}"}))
        return 1

    print(json.dumps(result))
    return 0 if result["status"] in ("ok", "partial") else 1


if __name__ == "__main__":
    sys.exit(main())
