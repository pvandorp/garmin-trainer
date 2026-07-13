#!/usr/bin/env python3
"""Tests for parse_workout_notes.py's pure logic: shorthand parsing, protocol
structure validation, HR segment bucketing, the VO2Max formula, and the
markdown field-insertion used to add one fact to a day sync_garmin.py already
rendered. Network fetch (Garmin activity/RHR calls) needs a live account and
isn't covered here.
Run with: python3 -m pytest test_parse_workout_notes.py
(or plain `python3 test_parse_workout_notes.py` for a lightweight self-check).
"""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "parse_workout_notes.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("parse_workout_notes", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_parse_shorthand_matches():
    mod = _load_module()
    result = mod.parse_shorthand("HI:152W REC:82W DIST:3km")
    assert result == {"hi_watts": 152.0, "rec_watts": 82.0, "dist_km": 3.0}


def test_parse_shorthand_case_and_spacing_insensitive():
    mod = _load_module()
    result = mod.parse_shorthand("warmed up, hi: 148.5w  rec:80w dist: 2.9 km, felt good")
    assert result == {"hi_watts": 148.5, "rec_watts": 80.0, "dist_km": 2.9}


def test_parse_shorthand_rejects_legacy_prose():
    mod = _load_module()
    legacy = "Intensive intervals: 154W, high 60RPM. Recovery intervals: 91W. Overall distance 2.9KM."
    assert mod.parse_shorthand(legacy) is None


def test_parse_shorthand_none_description():
    mod = _load_module()
    assert mod.parse_shorthand(None) is None


def test_validate_structure_accepts_within_tolerance():
    mod = _load_module()
    assert mod.validate_structure(mod.EXPECTED_ACTIVE_SECONDS)
    assert mod.validate_structure(mod.EXPECTED_ACTIVE_SECONDS + 480)  # real activity showed an 8-min gap
    assert mod.validate_structure(mod.EXPECTED_ACTIVE_SECONDS - 480)


def test_validate_structure_rejects_way_off():
    mod = _load_module()
    assert not mod.validate_structure(mod.EXPECTED_ACTIVE_SECONDS + 1200)
    assert not mod.validate_structure(60)


def _synthetic_samples(mod, warmup_hr=110, high_hr=150, recovery_hr=125):
    """One HR sample per second across the whole fixed protocol timeline."""
    samples = []
    t = 0
    for name, duration in mod._protocol_segments():
        hr = high_hr if name.startswith("high_") else (recovery_hr if name.startswith("recovery_") else warmup_hr)
        for _ in range(int(duration)):
            samples.append((t, hr))
            t += 1
    return samples


def test_bucket_hr_by_segment_and_averages():
    mod = _load_module()
    samples = _synthetic_samples(mod, warmup_hr=110, high_hr=150, recovery_hr=125)
    buckets = mod.bucket_hr_by_segment(samples)
    assert set(buckets.keys()) == {"warmup", "high_1", "recovery_1", "high_2", "recovery_2", "high_3", "recovery_3", "high_4", "recovery_4"}
    assert mod.average_by_kind(buckets, "high_") == 150.0
    assert mod.average_by_kind(buckets, "recovery_") == 125.0


def test_bucket_hr_by_segment_skips_none_values():
    mod = _load_module()
    samples = [(0, None), (1, 110), (601, None), (602, 150)]
    buckets = mod.bucket_hr_by_segment(samples)
    assert buckets["warmup"] == [110]
    assert buckets["high_1"] == [150]


def test_estimate_vo2max_reasonable_range():
    mod = _load_module()
    estimate = mod.estimate_vo2max(power_w=152, weight_kg=86, hr_high_avg=150, hr_rest=46, hr_max=185)
    assert estimate is not None
    assert 20 < estimate < 80  # sane physiological bound, not a tight assertion on the exact formula output


def test_estimate_vo2max_guards_against_bad_inputs():
    mod = _load_module()
    assert mod.estimate_vo2max(152, 0, 150, 46, 185) is None  # zero weight
    assert mod.estimate_vo2max(152, 86, 40, 46, 185) is None  # HR below rest
    assert mod.estimate_vo2max(152, 86, 150, 46, 140) is None  # hr_max below hr_high_avg


def test_insert_or_update_field_inserts_new_line():
    mod = _load_module()
    log = "# Training Log\n\n## 2026-06-07\n- Weight: unavailable\n- VO2Max (outdoor): unavailable\n"
    new_log, found = mod.insert_or_update_field(log, "2026-06-07", "VO2Max (indoor, estimated)", "47.2 (trend estimate)")
    assert found
    assert "VO2Max (indoor, estimated): 47.2 (trend estimate)" in new_log
    assert "Weight: unavailable" in new_log


def test_insert_or_update_field_replaces_existing_line():
    mod = _load_module()
    log = "## 2026-06-07\n- VO2Max (indoor, estimated): 40.0 (trend estimate)\n## 2026-06-08\n- Weight: 86.0 kg\n"
    new_log, found = mod.insert_or_update_field(log, "2026-06-07", "VO2Max (indoor, estimated)", "47.2 (trend estimate)")
    assert found
    assert new_log.count("VO2Max (indoor, estimated)") == 1
    assert "47.2" in new_log
    assert "Weight: 86.0 kg" in new_log  # next day's block untouched


def test_insert_or_update_field_reports_missing_day():
    mod = _load_module()
    log = "## 2026-06-07\n- Weight: unavailable\n"
    new_log, found = mod.insert_or_update_field(log, "2026-06-20", "VO2Max (indoor, estimated)", "47.2")
    assert not found
    assert new_log == log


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
