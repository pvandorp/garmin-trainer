#!/usr/bin/env python3
"""Tests for sync_garmin.py's pure rendering/merge logic.

Covers day-block rendering (including the missing-sleep flag and the
unavailable-field markers) and log merging (idempotent re-run, insertion
order, preamble preservation). The network-fetch half of the script needs a
live Garmin account and isn't covered here.
Run with: python3 -m pytest test_sync_garmin.py
(or plain `python3 test_sync_garmin.py` for a lightweight self-check).
"""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "sync_garmin.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("sync_garmin", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _full_record(date="2026-07-13"):
    return {
        "date": date,
        "weight_kg": 82.4,
        "sleep_tracked": True,
        "sleep_hours": 7.2,
        "training_status": "Productive",
        "recovery_time_hours": 18,
        "body_battery_range": (68, 22),
        "vo2max_outdoor": 47,
        "activities": ["Elliptical Interval Workout (45 min)"],
        "missing_fields": [],
    }


def test_render_day_block_full_data():
    mod = _load_module()
    block = mod.render_day_block(_full_record())
    assert "## 2026-07-13" in block
    assert "Weight: 82.4 kg" in block
    assert "Sleep: 7.2h (tracked)" in block
    assert "Body Battery: 68 -> 22" in block
    assert "VO2Max (outdoor): 47" in block
    assert "Elliptical Interval Workout (45 min)" in block


def test_render_day_block_missing_sleep():
    mod = _load_module()
    record = _full_record()
    record["sleep_tracked"] = False
    record["sleep_hours"] = None
    block = mod.render_day_block(record)
    assert "lower-confidence" in block
    assert "(tracked)" not in block


def test_render_day_block_fetch_failures():
    mod = _load_module()
    record = _full_record()
    record["weight_kg"] = None
    record["missing_fields"] = ["weight"]
    block = mod.render_day_block(record)
    assert "Weight: unavailable" in block
    assert "fetch unavailable for: weight" in block


def test_merge_log_inserts_into_empty():
    mod = _load_module()
    blocks = {"2026-07-13": mod.render_day_block(_full_record())}
    merged = mod.merge_log("", blocks)
    assert merged.startswith("# Training Log")
    assert "## 2026-07-13" in merged


def test_merge_log_is_idempotent():
    mod = _load_module()
    blocks = {"2026-07-13": mod.render_day_block(_full_record())}
    once = mod.merge_log("", blocks)
    twice = mod.merge_log(once, blocks)
    assert once == twice


def test_merge_log_replaces_same_day_and_keeps_order():
    mod = _load_module()
    day1 = mod.render_day_block(_full_record("2026-07-12"))
    day2 = mod.render_day_block(_full_record("2026-07-13"))
    existing = mod.merge_log("", {"2026-07-12": day1, "2026-07-13": day2})

    updated_day1 = mod.render_day_block({**_full_record("2026-07-12"), "weight_kg": 81.0})
    merged = mod.merge_log(existing, {"2026-07-12": updated_day1})

    assert "81.0 kg" in merged
    assert merged.index("## 2026-07-12") < merged.index("## 2026-07-13")


def test_merge_log_preserves_preamble():
    mod = _load_module()
    existing = "# Training Log\n\nSome intro note.\n\n## 2026-07-12\n- Weight: 80.0 kg\n"
    merged = mod.merge_log(existing, {"2026-07-13": mod.render_day_block(_full_record())})
    assert "Some intro note." in merged
    assert "## 2026-07-12" in merged
    assert "## 2026-07-13" in merged


if __name__ == "__main__":
    import sys

    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    failures = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {t.__name__}: {exc}")
    sys.exit(1 if failures else 0)
