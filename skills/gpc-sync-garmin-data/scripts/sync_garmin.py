#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["garminconnect>=0.2.0"]
# ///
"""sync_garmin -- deterministic pull of Garmin Connect data into training-log.md.

Fetches activities, sleep, weight, training status/recovery/body battery, and
outdoor VO2Max for each day since the last sync, and merges them into a
chronological markdown log (idempotent -- re-running never duplicates a day,
it replaces that day's block with fresh data).

Never handles Garmin credentials. Only ever attempts a silent, token-based
login against an already-cached session (see garmin_login.py). If that cache
is missing or invalid, this exits with status "auth_required" and instructs
the caller to run garmin_login.py -- it does not prompt, retry, or degrade
into asking for a password itself.

Usage:
  uv run scripts/sync_garmin.py --token-dir DIR --log-path FILE --state-file FILE

Output: one JSON object on stdout. Exit code 0 on success (even if some
per-day metrics were unavailable -- that's reported, not fatal), 1 if the
run could not proceed at all (auth required, or the log file could not be
written).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

DAY_HEADING_RE = re.compile(r"^## (\d{4}-\d{2}-\d{2})\s*$", re.MULTILINE)
# First-ever sync has no state file to resume from, so it needs a real baseline
# to start from. 30 days missed a live account's most recent weigh-in (manually
# logged ~6 weeks prior) -- weight/manual metrics are sparse by nature, so the
# first pull needs more runway than day-to-day resyncs do.
DEFAULT_LOOKBACK_DAYS = 90


# --------------------------------------------------------------------------
# Pure rendering/merge logic -- no network, fully unit-testable.
# --------------------------------------------------------------------------


def render_day_block(record: dict) -> str:
    """Render one day's record as a markdown block. Pure function."""
    lines = [f"## {record['date']}"]

    weight = record.get("weight_kg")
    lines.append(f"- Weight: {weight:.1f} kg" if weight is not None else "- Weight: unavailable")

    if record.get("sleep_tracked"):
        hours = record.get("sleep_hours")
        lines.append(f"- Sleep: {hours:.1f}h (tracked)" if hours is not None else "- Sleep: tracked, duration unavailable")
    else:
        lines.append("- Sleep: not tracked (watch not worn) -- readiness metrics for this day are lower-confidence")

    status = record.get("training_status")
    lines.append(f"- Training Status: {status}" if status else "- Training Status: unavailable")

    recovery = record.get("recovery_time_hours")
    lines.append(f"- Recovery Time: {recovery}h" if recovery is not None else "- Recovery Time: unavailable")

    battery = record.get("body_battery_range")
    lines.append(f"- Body Battery: {battery[0]} -> {battery[1]}" if battery else "- Body Battery: unavailable")

    vo2max = record.get("vo2max_outdoor")
    lines.append(f"- VO2Max (outdoor): {vo2max}" if vo2max is not None else "- VO2Max (outdoor): unavailable")

    activities = record.get("activities") or []
    lines.append("- Activities: " + (", ".join(activities) if activities else "none logged"))

    missing = record.get("missing_fields") or []
    if missing:
        lines.append(f"- (fetch unavailable for: {', '.join(missing)})")

    return "\n".join(lines) + "\n"


def merge_log(existing_text: str, day_blocks_by_date: dict) -> str:
    """Merge new/updated day blocks into the existing log text, sorted ascending.
    Preserves any preamble before the first day heading. Pure function."""
    if not day_blocks_by_date:
        return existing_text if existing_text else "# Training Log\n\n"

    preamble = "# Training Log\n\n"
    existing_by_date: dict[str, str] = {}
    if existing_text:
        first_match = DAY_HEADING_RE.search(existing_text)
        preamble = existing_text[: first_match.start()] if first_match else existing_text
        for match, next_match in zip(
            DAY_HEADING_RE.finditer(existing_text),
            list(DAY_HEADING_RE.finditer(existing_text))[1:] + [None],
        ):
            end = next_match.start() if next_match else len(existing_text)
            existing_by_date[match.group(1)] = existing_text[match.start() : end].rstrip("\n") + "\n"

    existing_by_date.update(day_blocks_by_date)
    ordered_dates = sorted(existing_by_date.keys())
    body = "\n".join(existing_by_date[d].rstrip("\n") for d in ordered_dates)
    return preamble.rstrip("\n") + "\n\n" + body + "\n"


# --------------------------------------------------------------------------
# Network fetch -- each metric isolated so one broken/renamed API call
# degrades that field only, rather than failing the whole sync.
# --------------------------------------------------------------------------


def fetch_day_record(client, day: date) -> dict:
    day_str = day.isoformat()
    record = {"date": day_str}
    missing = []

    try:
        acts = client.get_activities_by_date(day_str, day_str) or []
        record["activities"] = [
            f"{a.get('activityName', 'Unnamed activity')} "
            f"({round((a.get('duration') or 0) / 60)} min)"
            for a in acts
        ]
    except Exception:
        record["activities"] = []
        missing.append("activities")

    try:
        sleep = client.get_sleep_data(day_str)
        seconds = (sleep or {}).get("dailySleepDTO", {}).get("sleepTimeSeconds")
        record["sleep_tracked"] = bool(sleep) and seconds is not None
        record["sleep_hours"] = round(seconds / 3600, 1) if seconds else None
    except Exception:
        record["sleep_tracked"] = False
        record["sleep_hours"] = None
        missing.append("sleep")

    try:
        weigh_ins = client.get_body_composition(day_str, day_str) or {}
        entries = weigh_ins.get("dateWeightList") or []
        record["weight_kg"] = round(entries[0]["weight"] / 1000, 1) if entries else None
    except Exception:
        record["weight_kg"] = None
        missing.append("weight")

    # get_training_status bundles training status AND the most-recent VO2Max
    # estimate under nested per-device keys; there is no separate, working
    # get_max_metrics/recoveryTimeHours field despite what older docs imply
    # (confirmed against a live account: get_max_metrics always returns [],
    # and training-status responses carry no recoveryTimeHours key at all).
    try:
        status = client.get_training_status(day_str) or {}
        latest_by_device = (status.get("mostRecentTrainingStatus") or {}).get("latestTrainingStatusData") or {}
        device_status = next(iter(latest_by_device.values()), {})
        record["training_status"] = device_status.get("trainingStatusFeedbackPhrase")

        vo2max = status.get("mostRecentVO2Max") or {}
        # "generic"/"cycling" are themselves nested objects (calendarDate,
        # vo2MaxValue, vo2MaxPreciseValue, ...), not bare numbers -- confirmed
        # against a live account where an earlier version of this rendered
        # the raw dict into the log instead of the number.
        generic = vo2max.get("generic") or {}
        cycling = vo2max.get("cycling") or {}
        record["vo2max_outdoor"] = generic.get("vo2MaxValue") or cycling.get("vo2MaxValue")
    except Exception:
        record["training_status"] = None
        record["vo2max_outdoor"] = None
        missing.append("training_status")

    # Confirmed empty (no exception, genuinely no readings) on a live Fenix
    # 6X account -- may be a device-tier limitation. Left wired rather than
    # dropped in case it populates for devices/accounts that do support it.
    try:
        readiness = client.get_training_readiness(day_str) or []
        record["recovery_time_hours"] = readiness[0].get("recoveryTimeHours") if readiness else None
    except Exception:
        record["recovery_time_hours"] = None
        missing.append("training_readiness")

    try:
        battery = client.get_body_battery(day_str, day_str) or []
        if battery:
            values = battery[0].get("bodyBatteryValuesArray") or []
            record["body_battery_range"] = (values[0][1], values[-1][1]) if values else None
        else:
            record["body_battery_range"] = None
    except Exception:
        record["body_battery_range"] = None
        missing.append("body_battery")

    record["missing_fields"] = missing
    return record


def load_state(state_file: Path) -> dict:
    if state_file.exists():
        return json.loads(state_file.read_text())
    return {}


def save_state(state_file: Path, last_synced_through: str) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({"last_synced_through": last_synced_through}, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--token-dir", required=True, help="Directory holding the cached Garmin session token.")
    parser.add_argument("--log-path", required=True, help="Path to data/training-log.md.")
    parser.add_argument("--state-file", required=True, help="Path to the last-sync marker JSON.")
    args = parser.parse_args()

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
            "message": f"Garmin session missing or expired. Run: uv run scripts/garmin_login.py --token-dir {args.token_dir}",
            "error": str(exc),
        }))
        return 1

    state_file = Path(args.state_file)
    state = load_state(state_file)
    last_synced = state.get("last_synced_through")
    start = (datetime.strptime(last_synced, "%Y-%m-%d").date() + timedelta(days=1)) if last_synced else (
        date.today() - timedelta(days=DEFAULT_LOOKBACK_DAYS)
    )
    yesterday = date.today() - timedelta(days=1)

    day_blocks = {}
    days_synced = []
    days_missing_sleep = []
    cur = start
    while cur <= date.today():
        record = fetch_day_record(client, cur)
        day_blocks[record["date"]] = render_day_block(record)
        days_synced.append(record["date"])
        if not record["sleep_tracked"]:
            days_missing_sleep.append(record["date"])
        cur += timedelta(days=1)

    log_path = Path(args.log_path)
    existing_text = log_path.read_text() if log_path.exists() else ""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(merge_log(existing_text, day_blocks))

    if start <= yesterday:
        save_state(state_file, yesterday.isoformat())

    print(json.dumps({
        "status": "ok",
        "days_synced": days_synced,
        "days_missing_sleep": days_missing_sleep,
        "log_path": str(log_path),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
