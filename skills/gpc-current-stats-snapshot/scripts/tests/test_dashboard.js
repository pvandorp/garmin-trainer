// Tests for dashboard.js's pure functions: window filtering, the carried-
// forward-value dedup, and that the SVG builders produce well-formed output
// with real calendar-time date ticks. Run with: node test_dashboard.js
"use strict";
const assert = require("assert");
const path = require("path");
const {
  filterByWindow, sleepCompleteness, trainingFrequency, seriesFor, dedupeConsecutive,
  dailyBars, buildLineChartSVG, buildBarChartSVG, renderWindow,
} = require(path.join(__dirname, "..", "dashboard.js"));

function record(date, overrides = {}) {
  return { date, weight_kg: null, sleep_hours: null, vo2max_outdoor: null, vo2max_indoor: null, has_activity: false, ...overrides };
}

const tests = [];
function test(name, fn) { tests.push([name, fn]); }

test("filterByWindow keeps only the trailing N calendar days", () => {
  const records = ["2026-06-01", "2026-06-05", "2026-06-10", "2026-06-14"].map((d) => record(d));
  const result = filterByWindow(records, 7);
  assert.deepStrictEqual(result.map((r) => r.date), ["2026-06-10", "2026-06-14"]);
});

test("filterByWindow with 1 day keeps only the last record's date", () => {
  const records = ["2026-06-13", "2026-06-14"].map((d) => record(d));
  const result = filterByWindow(records, 1);
  assert.deepStrictEqual(result.map((r) => r.date), ["2026-06-14"]);
});

test("sleepCompleteness counts tracked nights", () => {
  const records = [record("d1", { sleep_hours: 7 }), record("d2"), record("d3", { sleep_hours: 6 })];
  assert.deepStrictEqual(sleepCompleteness(records), { tracked: 2, total: 3 });
});

test("trainingFrequency counts active days", () => {
  const records = [record("d1", { has_activity: true }), record("d2"), record("d3", { has_activity: true })];
  assert.strictEqual(trainingFrequency(records), 2);
});

test("seriesFor skips null/undefined values", () => {
  const records = [record("d1", { weight_kg: 86 }), record("d2"), record("d3", { weight_kg: 85.5 })];
  assert.deepStrictEqual(seriesFor(records, "weight_kg"), [["d1", 86], ["d3", 85.5]]);
});

test("dedupeConsecutive collapses repeated carried-forward values", () => {
  const points = [["d1", 38], ["d2", 38], ["d3", 38], ["d4", 39], ["d5", 39]];
  assert.deepStrictEqual(dedupeConsecutive(points), [["d1", 38], ["d4", 39]]);
});

test("dedupeConsecutive keeps every point when nothing repeats", () => {
  const points = [["d1", 1], ["d2", 2], ["d3", 3]];
  assert.deepStrictEqual(dedupeConsecutive(points), points);
});

test("dailyBars maps has_activity to 1/0", () => {
  const records = [record("d1", { has_activity: true }), record("d2")];
  assert.deepStrictEqual(dailyBars(records), [["d1", 1], ["d2", 0]]);
});

test("buildLineChartSVG is well-formed and carries real calendar date ticks", () => {
  const domain = { minDate: "2026-06-01", maxDate: "2026-06-30" };
  const svg = buildLineChartSVG("Weight", [{ name: "Weight", colorSlot: "blue", points: [["2026-06-01", 86], ["2026-06-30", 84]] }], domain);
  assert.strictEqual((svg.match(/<svg/g) || []).length, (svg.match(/<\/svg>/g) || []).length);
  assert.ok(svg.includes("06-01"), "expected a date tick near the domain start");
  assert.ok(svg.includes("06-30"), "expected a date tick near the domain end");
});

test("buildLineChartSVG spaces sparse points by real time, not by rank", () => {
  // A point on day 1 and a point on day 29 of a 30-day domain should land
  // near the far ends of the plot, not evenly split across the width the
  // way ordinal-index spacing would place two out of two points.
  const domain = { minDate: "2026-06-01", maxDate: "2026-06-30" };
  const svg = buildLineChartSVG("Weight", [{ name: "Weight", colorSlot: "blue", points: [["2026-06-01", 86], ["2026-06-02", 85.9]] }], domain);
  const circleXs = [...svg.matchAll(/<circle cx="([\d.]+)"/g)].map((m) => parseFloat(m[1]));
  const plotWidth = 640 - 44 - 16; // padLeft/padRight used inside buildLineChartSVG
  assert.ok(circleXs[1] - circleXs[0] < plotWidth * 0.1, "two adjacent days out of a 30-day domain should sit within ~10% of the plot width apart, not spread evenly across it the way ordinal-index spacing would");
});

test("buildLineChartSVG degrades gracefully with no data", () => {
  const svg = buildLineChartSVG("Weight", [{ name: "Weight", colorSlot: "blue", points: [] }], { minDate: "2026-06-01", maxDate: "2026-06-30" });
  assert.ok(svg.includes("no data in this window"));
});

test("buildBarChartSVG is well-formed and carries date ticks", () => {
  const bars = [["2026-06-01", 1], ["2026-06-02", 0], ["2026-06-03", 1]];
  const svg = buildBarChartSVG("Training days", bars);
  assert.strictEqual((svg.match(/<svg/g) || []).length, (svg.match(/<\/svg>/g) || []).length);
  assert.ok(svg.includes("06-01") || svg.includes("06-03"), "expected at least one date tick");
});

test("renderWindow runs end-to-end without throwing and reflects the window size", () => {
  const records = [];
  for (let i = 0; i < 40; i++) {
    const d = new Date(2026, 5, 1 + i).toISOString().slice(0, 10);
    records.push(record(d, { has_activity: i % 5 === 0, sleep_hours: i % 3 === 0 ? 7 : null }));
  }
  const result = renderWindow(records, 7);
  assert.ok(result.tiles.includes("/7 days"));
  assert.ok(result.frequencyChart.includes("<svg"));
});

let failures = 0;
for (const [name, fn] of tests) {
  try {
    fn();
    console.log(`PASS ${name}`);
  } catch (err) {
    failures++;
    console.log(`FAIL ${name}: ${err.message}`);
  }
}
process.exit(failures ? 1 : 0);
