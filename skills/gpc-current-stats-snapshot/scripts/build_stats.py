#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# ///
"""build_stats -- aggregate data/training-log.md into a "where am I now" view:
current-stats.md (source of truth) plus a self-contained HTML trend dashboard
(regenerated fresh every run, never diffed or versioned).

Pure stdlib, no network -- this skill only reads what gpc-sync-garmin-data and
gpc-parse-workout-notes already wrote to training-log.md.

Usage:
  python3 scripts/build_stats.py --log-path FILE --stats-out FILE --dashboard-out FILE
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DAY_HEADING_RE = re.compile(r"^## (\d{4}-\d{2}-\d{2})\s*$", re.MULTILINE)

FIELD_PATTERNS = {
    "weight_kg": re.compile(r"^- Weight:\s*([\d.]+)\s*kg", re.MULTILINE),
    "sleep_hours": re.compile(r"^- Sleep:\s*([\d.]+)h \(tracked\)", re.MULTILINE),
    "vo2max_outdoor": re.compile(r"^- VO2Max \(outdoor\):\s*([\d.]+)", re.MULTILINE),
    "vo2max_indoor": re.compile(r"^- VO2Max \(indoor, estimated\):\s*([\d.]+)", re.MULTILINE),
}
NO_ACTIVITY_RE = re.compile(r"^- Activities:\s*none logged\s*$", re.MULTILINE)


# --------------------------------------------------------------------------
# Parsing + stats -- pure, fully unit-testable.
# --------------------------------------------------------------------------


def parse_log(log_text: str) -> list:
    """Each day heading in training-log.md -> a record. Sorted ascending by date."""
    dates = DAY_HEADING_RE.findall(log_text)
    headings = list(DAY_HEADING_RE.finditer(log_text))
    records = []
    for i, match in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(log_text)
        block = log_text[match.end() : end]
        record = {"date": dates[i]}
        for key, pattern in FIELD_PATTERNS.items():
            field_match = pattern.search(block)
            record[key] = float(field_match.group(1)) if field_match else None
        record["has_activity"] = not bool(NO_ACTIVITY_RE.search(block))
        records.append(record)
    return sorted(records, key=lambda r: r["date"])


def latest_value(records: list, key: str):
    """(date, value) of the most recent record where `key` is not None. None if none found."""
    for record in reversed(records):
        if record.get(key) is not None:
            return record["date"], record[key]
    return None


def sleep_completeness(records: list, window_days: int = 14) -> dict:
    window = records[-window_days:]
    tracked = sum(1 for r in window if r.get("sleep_hours") is not None)
    return {"tracked": tracked, "total": len(window)}


def training_frequency(records: list, window_days: int) -> int:
    window = records[-window_days:]
    return sum(1 for r in window if r["has_activity"])


def compute_stats(records: list) -> dict:
    return {
        "weight": latest_value(records, "weight_kg"),
        "vo2max_outdoor": latest_value(records, "vo2max_outdoor"),
        "vo2max_indoor": latest_value(records, "vo2max_indoor"),
        "sleep_completeness_14d": sleep_completeness(records, 14),
        "training_frequency_7d": training_frequency(records, 7),
        "training_frequency_30d": training_frequency(records, 30),
    }


def render_stats_markdown(stats: dict) -> str:
    lines = ["# Current Stats", ""]

    weight = stats["weight"]
    lines.append(f"- **Weight:** {weight[1]:.1f} kg (as of {weight[0]})" if weight else "- **Weight:** no data logged yet")

    vo2_out = stats["vo2max_outdoor"]
    lines.append(f"- **VO2Max (outdoor, Garmin-measured):** {vo2_out[1]:.1f} (as of {vo2_out[0]})" if vo2_out else "- **VO2Max (outdoor):** unavailable")

    vo2_in = stats["vo2max_indoor"]
    lines.append(
        f"- **VO2Max (indoor, estimated):** {vo2_in[1]:.1f} (as of {vo2_in[0]}) -- trend estimate, not lab-measured"
        if vo2_in else "- **VO2Max (indoor, estimated):** no qualifying workout parsed yet"
    )

    sleep = stats["sleep_completeness_14d"]
    lines.append(f"- **Sleep tracking:** {sleep['tracked']} of the last {sleep['total']} nights have data -- readiness metrics on untracked nights are lower-confidence")

    lines.append(f"- **Training frequency:** {stats['training_frequency_7d']} of the last 7 days, {stats['training_frequency_30d']} of the last 30 days")

    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# HTML dashboard -- static "latest ever" tiles render server-side; the
# windowed tiles (sleep/frequency) and all four charts are rendered
# client-side by dashboard.js from the embedded raw records, so the 1d/7d/4w
# filter can recompute and redraw them without a server round-trip.
# --------------------------------------------------------------------------


def render_stat_tile(label: str, value: str, note: str = "") -> str:
    note_html = f'<div class="tile-note">{note}</div>' if note else ""
    return f'<div class="tile"><div class="tile-label">{label}</div><div class="tile-value">{value}</div>{note_html}</div>'


DASHBOARD_CSS = """
.viz-root { --surface-1: #fcfcfb; --page: #f9f9f7; --text-primary: #0b0b0b; --text-secondary: #52514e;
  --text-muted: #898781; --grid: #e1e0d9; --series-blue: #2a78d6; --series-aqua: #1baf7a; }
@media (prefers-color-scheme: dark) {
  .viz-root { --surface-1: #1a1a19; --page: #0d0d0d; --text-primary: #ffffff; --text-secondary: #c3c2b7;
    --text-muted: #898781; --grid: #2c2c2a; --series-blue: #3987e5; --series-aqua: #199e70; }
}
.viz-root { background: var(--page); color: var(--text-primary); font-family: system-ui, -apple-system, "Segoe UI", sans-serif; padding: 24px; }
.viz-root h1 { font-size: 20px; margin: 0 0 20px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
.filter-row { display: flex; gap: 6px; }
.filter-btn { font: inherit; font-size: 13px; border: none; background: var(--surface-1); color: var(--text-secondary);
  padding: 6px 14px; border-radius: 999px; cursor: pointer; }
.filter-btn.active { background: var(--series-blue); color: #ffffff; font-weight: 600; }
.kpi-row { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 24px; }
.tile { background: var(--surface-1); border-radius: 10px; padding: 14px 18px; min-width: 160px; flex: 1; }
.tile-label { font-size: 12px; color: var(--text-secondary); }
.tile-value { font-size: 28px; font-weight: 600; margin-top: 4px; }
.tile-note { font-size: 11px; color: var(--text-muted); margin-top: 4px; }
.chart-card { background: var(--surface-1); border-radius: 10px; padding: 12px; margin-bottom: 16px; overflow-x: auto; }
.chart-svg { width: 100%; height: auto; min-width: 480px; }
.chart-title { font-size: 13px; fill: var(--text-secondary); font-weight: 600; }
.gridline { stroke: var(--grid); stroke-width: 1; }
.axis-line { stroke: var(--grid); stroke-width: 1; }
.axis-label, .legend-label { font-size: 10px; fill: var(--text-muted); }
.end-label { font-size: 11px; fill: var(--text-secondary); font-weight: 600; }
.chart-empty { padding: 40px; text-align: center; color: var(--text-muted); }
.line-blue { fill: none; stroke: var(--series-blue); stroke-width: 2; }
.line-aqua { fill: none; stroke: var(--series-aqua); stroke-width: 2; }
.dot-blue { fill: var(--series-blue); stroke: var(--surface-1); stroke-width: 2; }
.dot-aqua { fill: var(--series-aqua); stroke: var(--surface-1); stroke-width: 2; }
.bar-blue { fill: var(--series-blue); }
"""

DASHBOARD_JS_PATH = Path(__file__).resolve().parent / "dashboard.js"


def render_dashboard_html(stats: dict, records: list) -> str:
    weight = stats["weight"]
    vo2_out = stats["vo2max_outdoor"]
    vo2_in = stats["vo2max_indoor"]

    static_tiles = "".join([
        render_stat_tile("Weight", f"{weight[1]:.1f} kg" if weight else "--", f"as of {weight[0]}" if weight else "no data yet"),
        render_stat_tile("VO2Max (outdoor)", f"{vo2_out[1]:.1f}" if vo2_out else "--", f"as of {vo2_out[0]}" if vo2_out else "Garmin-measured"),
        render_stat_tile("VO2Max (indoor, est.)", f"{vo2_in[1]:.1f}" if vo2_in else "--", "trend estimate" if vo2_in else "no workout parsed yet"),
    ])

    records_json = json.dumps(records)
    dashboard_js = DASHBOARD_JS_PATH.read_text()

    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Training Dashboard</title>
<style>{DASHBOARD_CSS}</style></head>
<body class="viz-root">
<h1>Training Dashboard
<span class="filter-row">
<button class="filter-btn" data-days="1">1D</button>
<button class="filter-btn" data-days="7">7D</button>
<button class="filter-btn" data-days="28">4W</button>
</span>
</h1>
<div class="kpi-row">{static_tiles}<span id="windowed-tiles" class="kpi-row" style="margin:0;padding:0;flex:1 1 100%;display:contents;"></span></div>
<div class="chart-card"><div id="weight-chart"></div></div>
<div class="chart-card"><div id="vo2-chart"></div></div>
<div class="chart-card"><div id="sleep-chart"></div></div>
<div class="chart-card"><div id="frequency-chart"></div></div>
<script type="application/json" id="records-data">{records_json}</script>
<script>{dashboard_js}</script>
</body></html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--log-path", required=True, help="Path to data/training-log.md.")
    parser.add_argument("--stats-out", required=True, help="Path to write current-stats.md.")
    parser.add_argument("--dashboard-out", required=True, help="Path to write the HTML dashboard.")
    args = parser.parse_args()

    log_path = Path(args.log_path)
    if not log_path.exists():
        print(json.dumps({"status": "error", "message": f"{args.log_path} doesn't exist yet -- run gpc-sync-garmin-data first."}))
        return 1

    records = parse_log(log_path.read_text())
    if not records:
        print(json.dumps({"status": "error", "message": "training-log.md has no day entries yet."}))
        return 1

    stats = compute_stats(records)

    stats_out = Path(args.stats_out)
    stats_out.parent.mkdir(parents=True, exist_ok=True)
    stats_out.write_text(render_stats_markdown(stats))

    dashboard_out = Path(args.dashboard_out)
    dashboard_out.parent.mkdir(parents=True, exist_ok=True)
    dashboard_out.write_text(render_dashboard_html(stats, records))

    print(json.dumps({
        "status": "ok",
        "stats_path": str(stats_out),
        "dashboard_path": str(dashboard_out),
        "days_in_log": len(records),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
