#!/usr/bin/env python3
"""Tests for build_stats.py: log parsing, the stat computations (latest value,
sleep completeness, training frequency), and that current-stats.md and the
dashboard HTML shell render correctly for both populated and empty data. Pure
stdlib, no network -- everything in this skill is testable this way. Chart
rendering itself lives in dashboard.js (client-side, filterable) and is
covered by scripts/tests/test_dashboard.js, not here.
Run with: python3 -m pytest test_build_stats.py
(or plain `python3 test_build_stats.py` for a lightweight self-check).
"""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "build_stats.py"

SAMPLE_LOG = """# Training Log

## 2026-06-01
- Weight: 86.0 kg
- Sleep: 6.2h (tracked)
- Training Status: MAINTAINING_1
- Recovery Time: unavailable
- Body Battery: 49 -> 34
- VO2Max (outdoor): unavailable
- Activities: Cardio (64 min)
## 2026-06-02
- Weight: unavailable
- Sleep: not tracked (watch not worn) -- readiness metrics for this day are lower-confidence
- Training Status: unavailable
- Recovery Time: unavailable
- Body Battery: unavailable
- VO2Max (outdoor): unavailable
- Activities: none logged
## 2026-06-07
- Weight: unavailable
- Sleep: not tracked (watch not worn) -- readiness metrics for this day are lower-confidence
- Training Status: DETRAINING
- Recovery Time: unavailable
- Body Battery: unavailable
- VO2Max (outdoor): 38.0
- Activities: Cardio VO2Max (43 min)
- VO2Max (indoor, estimated): 31.0 (trend estimate, not lab-measured)
"""


def _load_module():
    spec = importlib.util.spec_from_file_location("build_stats", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_parse_log_extracts_all_fields():
    mod = _load_module()
    records = mod.parse_log(SAMPLE_LOG)
    assert [r["date"] for r in records] == ["2026-06-01", "2026-06-02", "2026-06-07"]
    first = records[0]
    assert first["weight_kg"] == 86.0
    assert first["sleep_hours"] == 6.2
    assert first["has_activity"] is True
    third = records[2]
    assert third["vo2max_outdoor"] == 38.0
    assert third["vo2max_indoor"] == 31.0
    assert third["weight_kg"] is None


def test_parse_log_no_activity_flag():
    mod = _load_module()
    records = mod.parse_log(SAMPLE_LOG)
    assert records[1]["has_activity"] is False


def test_latest_value_finds_most_recent_non_null():
    mod = _load_module()
    records = mod.parse_log(SAMPLE_LOG)
    assert mod.latest_value(records, "weight_kg") == ("2026-06-01", 86.0)
    assert mod.latest_value(records, "vo2max_outdoor") == ("2026-06-07", 38.0)


def test_latest_value_none_when_never_present():
    mod = _load_module()
    records = mod.parse_log(SAMPLE_LOG)
    assert mod.latest_value(records, "vo2max_indoor_series_missing_key") is None


def test_sleep_completeness_counts_tracked_nights():
    mod = _load_module()
    records = mod.parse_log(SAMPLE_LOG)
    result = mod.sleep_completeness(records, window_days=14)
    assert result == {"tracked": 1, "total": 3}


def test_training_frequency_counts_active_days():
    mod = _load_module()
    records = mod.parse_log(SAMPLE_LOG)
    assert mod.training_frequency(records, window_days=30) == 2


def test_render_stats_markdown_handles_empty_stats():
    mod = _load_module()
    stats = mod.compute_stats([])
    md = mod.render_stats_markdown(stats)
    assert "no data logged yet" in md
    assert "no qualifying workout parsed yet" in md


def test_render_stats_markdown_populated():
    mod = _load_module()
    records = mod.parse_log(SAMPLE_LOG)
    stats = mod.compute_stats(records)
    md = mod.render_stats_markdown(stats)
    assert "86.0 kg" in md
    assert "38.0" in md
    assert "31.0" in md
    assert "trend estimate" in md


def test_dashboard_html_well_formed_end_to_end():
    mod = _load_module()
    records = mod.parse_log(SAMPLE_LOG)
    stats = mod.compute_stats(records)
    html = mod.render_dashboard_html(stats, records)
    assert html.count("<div") == html.count("</div>")
    assert "86.0 kg" in html  # static "latest ever" tile, unaffected by the client-side filter
    assert '<button class="filter-btn" data-days="1">' in html
    assert '<button class="filter-btn" data-days="7">' in html
    assert '<button class="filter-btn" data-days="28">' in html
    assert 'id="records-data"' in html
    assert "2026-06-01" in html  # embedded records JSON
    assert "function buildLineChartSVG" in html  # dashboard.js actually got inlined, not just referenced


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
