// Client-side rendering engine for the training dashboard. Pure functions at
// the top (filtering, stats, SVG builders) are exported for Node-based unit
// tests; the DOM-wiring block at the bottom only runs inside a real browser.

const DAY_MS = 24 * 60 * 60 * 1000;

function filterByWindow(records, days) {
  if (!records.length) return [];
  const lastDate = new Date(`${records[records.length - 1].date}T00:00:00`);
  const cutoff = new Date(lastDate);
  cutoff.setDate(cutoff.getDate() - (days - 1));
  return records.filter((r) => new Date(`${r.date}T00:00:00`) >= cutoff);
}

function sleepCompleteness(records) {
  const tracked = records.filter((r) => r.sleep_hours !== null && r.sleep_hours !== undefined).length;
  return { tracked, total: records.length };
}

function trainingFrequency(records) {
  return records.filter((r) => r.has_activity).length;
}

function seriesFor(records, key) {
  return records.filter((r) => r[key] !== null && r[key] !== undefined).map((r) => [r.date, r[key]]);
}

// Garmin reports "most recent known value" on every day queried, not a fresh
// reading -- e.g. outdoor VO2Max repeats the same number for weeks. Plotting
// every repeat clutters the chart with non-events and hides the real jumps.
// Collapse consecutive identical values down to the point where each value
// first appears.
function dedupeConsecutive(points) {
  const out = [];
  for (const [d, v] of points) {
    if (out.length === 0 || out[out.length - 1][1] !== v) out.push([d, v]);
  }
  return out;
}

function dailyBars(records) {
  return records.map((r) => [r.date, r.has_activity ? 1 : 0]);
}

function scale(value, domainMin, domainMax, rangeMin, rangeMax) {
  if (domainMax === domainMin) return (rangeMin + rangeMax) / 2;
  return rangeMin + ((value - domainMin) / (domainMax - domainMin)) * (rangeMax - rangeMin);
}

function dayOffset(dateStr, minDateStr) {
  return (new Date(`${dateStr}T00:00:00`) - new Date(`${minDateStr}T00:00:00`)) / DAY_MS;
}

function formatDateShort(dateStr) {
  return dateStr.slice(5); // "YYYY-MM-DD" -> "MM-DD"
}

function addDays(dateStr, days) {
  const d = new Date(`${dateStr}T00:00:00`);
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

// domain: {minDate, maxDate} (YYYY-MM-DD) -- the full window being displayed,
// NOT just the dates that happen to have a value. This is what keeps sparse
// series (a weigh-in every couple of weeks) honestly spaced in real time
// instead of evenly smeared across the chart width.
function buildLineChartSVG(title, series, domain, width = 640, height = 220) {
  const padLeft = 44, padRight = 16, padTop = 28, padBottom = 40;
  const plotW = width - padLeft - padRight, plotH = height - padTop - padBottom;

  const allPoints = series.flatMap((s) => s.points);
  if (!allPoints.length) return `<div class="chart-empty">${title}: no data in this window</div>`;

  const maxOffset = Math.max(dayOffset(domain.maxDate, domain.minDate), 1);
  const values = allPoints.map((p) => p[1]);
  let yMin = Math.min(...values), yMax = Math.max(...values);
  if (yMin === yMax) { yMin -= 1; yMax += 1; }
  const yPad = (yMax - yMin) * 0.1;
  yMin -= yPad; yMax += yPad;

  const xOf = (d) => scale(dayOffset(d, domain.minDate), 0, maxOffset, padLeft, padLeft + plotW);
  const yOf = (v) => scale(v, yMin, yMax, padTop + plotH, padTop);
  const baselineY = padTop + plotH;

  let svg = `<svg viewBox="0 0 ${width} ${height}" class="chart-svg" role="img" aria-label="${title}">`;
  svg += `<text x="${padLeft}" y="16" class="chart-title">${title}</text>`;

  const gridLines = 4;
  for (let i = 0; i <= gridLines; i++) {
    const yVal = yMin + ((yMax - yMin) * i) / gridLines;
    const yPx = yOf(yVal);
    svg += `<line x1="${padLeft}" y1="${yPx.toFixed(1)}" x2="${width - padRight}" y2="${yPx.toFixed(1)}" class="gridline"/>`;
    svg += `<text x="${padLeft - 6}" y="${(yPx + 3).toFixed(1)}" class="axis-label" text-anchor="end">${yVal.toFixed(0)}</text>`;
  }

  svg += `<line x1="${padLeft}" y1="${baselineY}" x2="${width - padRight}" y2="${baselineY}" class="axis-line"/>`;
  const dateTickCount = Math.min(5, Math.max(2, Math.round(maxOffset) + 1));
  for (let i = 0; i < dateTickCount; i++) {
    const frac = dateTickCount === 1 ? 0 : i / (dateTickCount - 1);
    const tickDate = addDays(domain.minDate, Math.round(maxOffset * frac));
    const tickX = xOf(tickDate);
    svg += `<text x="${tickX.toFixed(1)}" y="${baselineY + 16}" class="axis-label" text-anchor="middle">${formatDateShort(tickDate)}</text>`;
  }

  for (const s of series) {
    const pts = [...s.points].sort();
    if (!pts.length) continue;
    const path = pts.map(([d, v]) => `${xOf(d).toFixed(1)},${yOf(v).toFixed(1)}`).join(" ");
    svg += `<polyline points="${path}" class="line-${s.colorSlot}"/>`;
    for (const [d, v] of pts) {
      svg += `<circle cx="${xOf(d).toFixed(1)}" cy="${yOf(v).toFixed(1)}" r="4" class="dot-${s.colorSlot}"><title>${d}: ${v}</title></circle>`;
    }
    const [lastD, lastV] = pts[pts.length - 1];
    svg += `<text x="${(xOf(lastD) + 8).toFixed(1)}" y="${(yOf(lastV) + 4).toFixed(1)}" class="end-label end-label-${s.colorSlot}">${lastV}</text>`;
  }

  if (series.length > 1) {
    const legendY = height - 8;
    let legendX = padLeft;
    for (const s of series) {
      svg += `<circle cx="${legendX}" cy="${legendY}" r="4" class="dot-${s.colorSlot}"/>`;
      svg += `<text x="${legendX + 10}" y="${legendY + 4}" class="legend-label">${s.name}</text>`;
      legendX += 16 + s.name.length * 7 + 20;
    }
  }

  svg += "</svg>";
  return svg;
}

function buildBarChartSVG(title, bars, width = 640, height = 220) {
  const padLeft = 44, padRight = 16, padTop = 32, padBottom = 40;
  const plotW = width - padLeft - padRight, plotH = height - padTop - padBottom;
  if (!bars.length) return `<div class="chart-empty">${title}: no data in this window</div>`;

  const maxCount = Math.max(...bars.map(([, c]) => c), 1);
  const slotW = plotW / bars.length;
  const barW = Math.min(24, slotW * 0.6);
  const baselineY = padTop + plotH;

  let svg = `<svg viewBox="0 0 ${width} ${height}" class="chart-svg" role="img" aria-label="${title}">`;
  svg += `<text x="${padLeft}" y="16" class="chart-title">${title}</text>`;
  svg += `<line x1="${padLeft}" y1="${baselineY}" x2="${width - padRight}" y2="${baselineY}" class="axis-line"/>`;

  // Each bar's exact count rides the hover tooltip, not an inline label --
  // this chart is a per-day 0/1 indicator, so a "1" printed above every
  // active bar is a number on every point (the anti-pattern this project's
  // dataviz guidance calls out), not a value worth reading at a glance.
  bars.forEach(([label, count], i) => {
    const cx = padLeft + slotW * (i + 0.5);
    const barH = maxCount ? (count / maxCount) * plotH : 0;
    const y = baselineY - barH;
    svg += `<rect x="${(cx - barW / 2).toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${barH.toFixed(1)}" rx="4" class="bar-blue"><title>${label}: ${count}</title></rect>`;
  });

  const tickCount = Math.min(bars.length, 6);
  for (let i = 0; i < tickCount; i++) {
    const barIndex = tickCount === 1 ? 0 : Math.round((i / (tickCount - 1)) * (bars.length - 1));
    const cx = padLeft + slotW * (barIndex + 0.5);
    svg += `<text x="${cx.toFixed(1)}" y="${baselineY + 16}" class="axis-label" text-anchor="middle">${formatDateShort(bars[barIndex][0])}</text>`;
  }

  svg += "</svg>";
  return svg;
}

function renderTile(label, value, note = "") {
  const noteHtml = note ? `<div class="tile-note">${note}</div>` : "";
  return `<div class="tile"><div class="tile-label">${label}</div><div class="tile-value">${value}</div>${noteHtml}</div>`;
}

function renderWindow(allRecords, days) {
  const windowed = filterByWindow(allRecords, days);
  const sleep = sleepCompleteness(windowed);
  const freq = trainingFrequency(windowed);
  const domain = windowed.length
    ? { minDate: windowed[0].date, maxDate: windowed[windowed.length - 1].date }
    : { minDate: "2026-01-01", maxDate: "2026-01-01" };

  const tiles =
    renderTile("Training frequency", `${freq}/${windowed.length} days`, `in the last ${days} day${days === 1 ? "" : "s"}`) +
    renderTile("Sleep data", `${sleep.tracked}/${sleep.total} nights`, "lower-confidence readiness on untracked nights");

  const weightChart = buildLineChartSVG("Weight (kg)", [{ name: "Weight", colorSlot: "blue", points: seriesFor(windowed, "weight_kg") }], domain);
  const vo2Chart = buildLineChartSVG("VO2Max", [
    { name: "Outdoor (measured)", colorSlot: "blue", points: dedupeConsecutive(seriesFor(windowed, "vo2max_outdoor")) },
    { name: "Indoor (estimated)", colorSlot: "aqua", points: seriesFor(windowed, "vo2max_indoor") },
  ], domain);
  const sleepChart = buildLineChartSVG("Sleep (hours/night)", [{ name: "Sleep", colorSlot: "blue", points: seriesFor(windowed, "sleep_hours") }], domain);
  const frequencyChart = buildBarChartSVG("Training days", dailyBars(windowed));

  return { tiles, weightChart, vo2Chart, sleepChart, frequencyChart };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    filterByWindow, sleepCompleteness, trainingFrequency, seriesFor, dedupeConsecutive, dailyBars,
    buildLineChartSVG, buildBarChartSVG, renderTile, renderWindow,
  };
}

if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", () => {
    const dataEl = document.getElementById("records-data");
    const allRecords = JSON.parse(dataEl.textContent);
    const windowedTiles = document.getElementById("windowed-tiles");
    const weightChartEl = document.getElementById("weight-chart");
    const vo2ChartEl = document.getElementById("vo2-chart");
    const sleepChartEl = document.getElementById("sleep-chart");
    const frequencyChartEl = document.getElementById("frequency-chart");
    const buttons = document.querySelectorAll(".filter-btn");

    function apply(days) {
      const result = renderWindow(allRecords, days);
      windowedTiles.innerHTML = result.tiles;
      weightChartEl.innerHTML = result.weightChart;
      vo2ChartEl.innerHTML = result.vo2Chart;
      sleepChartEl.innerHTML = result.sleepChart;
      frequencyChartEl.innerHTML = result.frequencyChart;
      buttons.forEach((b) => { b.classList.toggle("active", Number(b.dataset.days) === days); });
    }

    buttons.forEach((b) => { b.addEventListener("click", () => apply(Number(b.dataset.days))); });
    apply(7);
  });
}
