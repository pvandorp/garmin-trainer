#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = ["garminconnect>=0.2.0"]
# ///
"""parse_workout_notes -- estimate indoor VO2Max from the elliptical protocol's
shorthand notes and Garmin's raw per-sample heart-rate stream, and record it
into training-log.md.

The elliptical isn't a connected sensor, so Garmin never receives its
resistance/power/distance -- the user logs those in the completed activity's
description as a strict shorthand (`HI:152W REC:82W DIST:3km`). Garmin also
never breaks the activity into per-interval laps (confirmed against a live
account: every recorded activity has exactly one lap, regardless of type), so
per-interval heart rate is derived here instead, by walking the activity's
raw per-sample time series against the protocol's known, fixed timeline
(10 min warmup, 4x[4 min high / 3 min recovery]) using elapsed duration as
the clock. (Garmin's "moving duration" metric was tried first since it
excludes paused time, but it's GPS/distance-driven and confirmed to stay at
0 for the whole activity on a real indoor elliptical session -- there's no
distance sensor to detect motion from. Elapsed duration is the field that's
actually populated indoors, at the cost of not excluding pauses.)

Never handles Garmin credentials -- same silent, token-only login as
sync_garmin.py; fails the same way if the cache is missing or invalid.

Usage:
  uv run scripts/parse_workout_notes.py --token-dir DIR --log-path FILE --state-file FILE --hr-max-bpm 185
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DAY_HEADING_RE = re.compile(r"^## (\d{4}-\d{2}-\d{2})\s*$", re.MULTILINE)
SHORTHAND_RE = re.compile(
    r"HI:\s*(?P<hi>\d+(?:\.\d+)?)\s*W\s+REC:\s*(?P<rec>\d+(?:\.\d+)?)\s*W\s+DIST:\s*(?P<dist>\d+(?:\.\d+)?)\s*km",
    re.IGNORECASE,
)

# The fixed indoor VO2Max protocol (Norwegian 4x4 variant, 3-min recovery).
WARMUP_SECONDS = 600
HIGH_SECONDS = 240
RECOVERY_SECONDS = 180
NUM_INTERVALS = 4
EXPECTED_ACTIVE_SECONDS = WARMUP_SECONDS + NUM_INTERVALS * (HIGH_SECONDS + RECOVERY_SECONDS)  # 2280s / 38min
# Wide: elapsed duration (unlike the GPS-driven moving-duration that turned
# out to be unusable indoors) includes setup/pause slop and doesn't exclude
# the post-protocol cooldown/stretch if it's part of the same recording. A
# real elliptical activity showed an 8-minute gap against the fixed protocol
# total -- tuned to accommodate that, but this is a best-effort heuristic
# that should be revisited once more real activities have gone through it.
STRUCTURE_TOLERANCE_SECONDS = 600


def _protocol_segments() -> list:
    """Ordered (segment_name, duration_seconds) pairs for the fixed protocol."""
    segments = [("warmup", WARMUP_SECONDS)]
    for i in range(1, NUM_INTERVALS + 1):
        segments.append((f"high_{i}", HIGH_SECONDS))
        segments.append((f"recovery_{i}", RECOVERY_SECONDS))
    return segments


# --------------------------------------------------------------------------
# Pure logic -- no network, fully unit-testable.
# --------------------------------------------------------------------------


def parse_shorthand(description: str) -> dict | None:
    """Strictly parse the `HI:...W REC:...W DIST:...km` shorthand. None if it
    doesn't match -- legacy free-text notes and typos are skipped, not guessed."""
    if not description:
        return None
    match = SHORTHAND_RE.search(description)
    if not match:
        return None
    return {
        "hi_watts": float(match.group("hi")),
        "rec_watts": float(match.group("rec")),
        "dist_km": float(match.group("dist")),
    }


def validate_structure(total_elapsed_seconds: float) -> bool:
    """True if the activity's actual elapsed duration roughly matches the fixed
    protocol's active time -- guards against segmenting HR against a workout
    that wasn't actually this protocol."""
    return abs(total_elapsed_seconds - EXPECTED_ACTIVE_SECONDS) <= STRUCTURE_TOLERANCE_SECONDS


def bucket_hr_by_segment(samples: list) -> dict:
    """samples: list of (moving_duration_seconds, hr_value) pairs, hr_value may
    be None. Returns {segment_name: [hr values in that window]} by walking the
    fixed protocol's cumulative time boundaries. Pure function."""
    segments = _protocol_segments()
    boundaries = []
    cursor = 0.0
    for name, duration in segments:
        boundaries.append((name, cursor, cursor + duration))
        cursor += duration

    buckets = {name: [] for name, _, _ in boundaries}
    for elapsed, hr in samples:
        if hr is None:
            continue
        for name, start, end in boundaries:
            if start <= elapsed < end:
                buckets[name].append(hr)
                break
    return buckets


def average_by_kind(buckets: dict, kind: str) -> float | None:
    """Average HR across all segments whose name starts with `kind` ('high_' or
    'recovery_'), pooling every sample from every matching segment."""
    values = [v for name, vs in buckets.items() if name.startswith(kind) for v in vs]
    return sum(values) / len(values) if values else None


def estimate_vo2max(power_w: float, weight_kg: float, hr_high_avg: float, hr_rest: float, hr_max: float) -> float | None:
    """ACSM submax leg-ergometry VO2 estimate at the high-interval workload,
    extrapolated to VO2max via the classic HR-reserve method. An estimate, not
    a lab measurement -- always label it as such wherever it's surfaced."""
    if weight_kg <= 0 or hr_high_avg <= hr_rest or hr_max <= hr_high_avg:
        return None
    vo2_submax = 10.8 * (power_w / weight_kg) + 7
    return round(vo2_submax * (hr_max - hr_rest) / (hr_high_avg - hr_rest), 1)


def insert_or_update_field(existing_text: str, date_str: str, field_label: str, value_line: str):
    """Insert or replace a single `- {field_label}: ...` bullet inside the
    `## {date_str}` block of a training-log.md-shaped text. Returns
    (new_text, day_found). Leaves the rest of the file untouched -- this
    workflow adds one fact to a day sync_garmin.py already rendered, it never
    re-renders the whole block."""
    match = re.search(rf"^## {re.escape(date_str)}\s*$", existing_text, re.MULTILINE)
    if not match:
        return existing_text, False

    next_heading = DAY_HEADING_RE.search(existing_text, match.end())
    block_end = next_heading.start() if next_heading else len(existing_text)
    block = existing_text[match.end() : block_end]

    field_line_re = re.compile(rf"^- {re.escape(field_label)}:.*$", re.MULTILINE)
    new_line = f"- {field_label}: {value_line}"
    if field_line_re.search(block):
        new_block = field_line_re.sub(new_line, block, count=1)
    else:
        new_block = block.rstrip("\n") + f"\n{new_line}\n"

    return existing_text[: match.end()] + new_block + existing_text[block_end:], True


# --------------------------------------------------------------------------
# Network fetch -- impure, needs a live Garmin session.
# --------------------------------------------------------------------------


def find_candidate_activities(client, already_parsed: set) -> list:
    activities = client.get_activities(0, 50) or []
    return [
        a for a in activities
        if "vo2max" in (a.get("activityName") or "").lower()
        and a.get("activityId") not in already_parsed
    ]


def elapsed_duration_hr_samples(client, activity_id) -> list:
    details = client.get_activity_details(activity_id) or {}
    descriptors = {d["key"]: d["metricsIndex"] for d in details.get("metricDescriptors", [])}
    hr_idx = descriptors.get("directHeartRate")
    dur_idx = descriptors.get("sumElapsedDuration")
    if hr_idx is None or dur_idx is None:
        return []
    samples = []
    for frame in details.get("activityDetailMetrics", []):
        values = frame.get("metrics", [])
        if len(values) > max(hr_idx, dur_idx):
            samples.append((values[dur_idx], values[hr_idx]))
    return samples


def rest_hr_for_date(client, day_str: str) -> float | None:
    try:
        data = client.get_rhr_day(day_str) or {}
        entries = (data.get("allMetrics", {}).get("metricsMap", {}) or {}).get("WELLNESS_RESTING_HEART_RATE") or []
        return entries[0]["value"] if entries else None
    except Exception:
        return None


def latest_weight_kg(log_text: str) -> float | None:
    """Most recent non-'unavailable' Weight line in training-log.md, scanning
    day blocks newest first."""
    for date_str in sorted(DAY_HEADING_RE.findall(log_text), reverse=True):
        block_match = re.search(rf"^## {re.escape(date_str)}\s*$([\s\S]*?)(?=^## |\Z)", log_text, re.MULTILINE)
        if not block_match:
            continue
        weight_match = re.search(r"^- Weight:\s*([\d.]+)\s*kg", block_match.group(1), re.MULTILINE)
        if weight_match:
            return float(weight_match.group(1))
    return None


def load_state(state_file: Path) -> dict:
    if state_file.exists():
        return json.loads(state_file.read_text())
    return {"parsed_activity_ids": []}


def save_state(state_file: Path, state: dict) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--token-dir", required=True)
    parser.add_argument("--log-path", required=True, help="Path to data/training-log.md.")
    parser.add_argument("--state-file", required=True, help="Path to the parsed-activities marker JSON.")
    parser.add_argument("--hr-max-bpm", type=float, default=None, help="User's known/estimated max HR. Required to compute an estimate.")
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
            "message": f"Garmin session missing or expired. Run: uv run ../gpc-sync-garmin-data/scripts/garmin_login.py --token-dir {args.token_dir}",
            "error": str(exc),
        }))
        return 1

    log_path = Path(args.log_path)
    if not log_path.exists():
        print(json.dumps({"status": "error", "message": f"{args.log_path} doesn't exist yet -- run gpc-sync-garmin-data first."}))
        return 1
    log_text = log_path.read_text()

    state = load_state(Path(args.state_file))
    already_parsed = set(state.get("parsed_activity_ids", []))

    candidates = find_candidate_activities(client, already_parsed)
    estimated, skipped = [], []

    for activity in candidates:
        activity_id = activity["activityId"]
        day_str = activity["startTimeLocal"].split(" ")[0]
        details = client.get_activity(activity_id) or {}
        parsed = parse_shorthand(details.get("description"))
        if not parsed:
            # Retriable, not permanent: the user can edit a Garmin activity's
            # description after the fact, so a bad note today may be a good
            # one on the next run.
            skipped.append({"activityId": activity_id, "date": day_str, "reason": "notes_not_in_shorthand"})
            continue

        samples = elapsed_duration_hr_samples(client, activity_id)
        total_elapsed = samples[-1][0] if samples else 0
        if not validate_structure(total_elapsed):
            skipped.append({"activityId": activity_id, "date": day_str, "reason": "structure_mismatch"})
            already_parsed.add(activity_id)
            continue

        buckets = bucket_hr_by_segment(samples)
        hr_high_avg = average_by_kind(buckets, "high_")
        if hr_high_avg is None:
            skipped.append({"activityId": activity_id, "date": day_str, "reason": "no_hr_in_high_segments"})
            already_parsed.add(activity_id)
            continue

        if args.hr_max_bpm is None:
            skipped.append({"activityId": activity_id, "date": day_str, "reason": "hr_max_not_configured"})
            continue  # don't mark parsed -- retry once hr_max_bpm is configured

        hr_rest = rest_hr_for_date(client, day_str)
        weight_kg = latest_weight_kg(log_text)
        if hr_rest is None or weight_kg is None:
            # Retriable: more history syncing later can fill in weight/RHR.
            skipped.append({"activityId": activity_id, "date": day_str, "reason": "missing_hr_rest_or_weight"})
            continue

        vo2max = estimate_vo2max(parsed["hi_watts"], weight_kg, hr_high_avg, hr_rest, args.hr_max_bpm)
        if vo2max is None:
            # Retriable: a corrected hr_max_bpm could change this outcome.
            skipped.append({"activityId": activity_id, "date": day_str, "reason": "formula_out_of_range"})
            continue

        log_text, day_found = insert_or_update_field(
            log_text, day_str, "VO2Max (indoor, estimated)", f"{vo2max} (trend estimate, not lab-measured)"
        )
        if not day_found:
            skipped.append({"activityId": activity_id, "date": day_str, "reason": "day_not_in_log_yet"})
            continue

        estimated.append({"activityId": activity_id, "date": day_str, "vo2max_estimate": vo2max})
        already_parsed.add(activity_id)

    log_path.write_text(log_text)
    save_state(Path(args.state_file), {"parsed_activity_ids": sorted(already_parsed)})

    print(json.dumps({"status": "ok", "estimated": estimated, "skipped": skipped}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
