import { api } from "./api.js";
import { byId, chip, el, emoji, levels, meter, showError, svg } from "./dom.js";
import { loading } from "./mascot.js";
import { summarize } from "./report-summary.js";

// Reuse the rank accent tokens for chart segments.
// Reuse the rank accent tokens for chart segments.
const colors = ["--critical", "--high", "--medium", "--low"].map((name) => `var(${name})`);
const target = byId("metrics");
const limit = 100;

// The existing list endpoint supplies status-by-department and active critical counts.
export async function campusStats() {
  const rows = new Map();
  for (let offset = 0; offset <= 100000; offset += limit) {
    const page = await api(`/complaints?limit=${limit}&offset=${offset}`);
    for (const row of page) rows.set(row.tracking_id, row);
    if (page.length < limit) return summarize([...rows.values()]);
  }
  throw new Error("The campus totals exceed the available list range.");
}

function bars(rows) {
  const list = el("ul", undefined, "bar-list");
  // Scale hotspot bars against the most active building.
  // Scale hotspot bars against the most active building.
  const max = Math.max(1, ...rows.map(({ count }) => count));
  for (const { label, count } of rows) {
    const item = el("li");
    const values = el("div", undefined, "bar-label");
    values.append(el("span", label), el("strong", count));
    // Use visible values alongside the decorative SVG.
    const bar = svg("svg", { viewBox: "0 0 100 9", "aria-hidden": "true" });
    bar.setAttribute("preserveAspectRatio", "none");
    const shape = { height: 9, rx: 4 };
    bar.append(svg("rect", { ...shape, width: 100, class: "chart-track" }),
      svg("rect", {
        ...shape, width: count / max * 100, fill: "var(--grape)", class: "chart-fill",
      }));
    item.append(values, bar);
    list.append(item);
  }
  return rows.length ? list : el("p", "Building hotspots appear after reports are submitted.");
}

function ring(segments, center) {
  const chart = svg("svg", { viewBox: "0 0 120 120", "aria-hidden": "true", class: "ring" });
  const circle = { cx: 60, cy: 60, r: 46, fill: "none", "stroke-width": 13, pathLength: 100 };
  chart.append(svg("circle", { ...circle, class: "ring-track" }));
  const group = svg("g", { class: "ring-progress" });
  let offset = 0;
  // Progress segments use a normalized circumference instead of hard-coded arc paths.
  for (const [share, color] of segments) {
    if (share <= 0) continue;
    group.append(svg("circle", {
      ...circle, stroke: color, "stroke-dasharray": share + " 100",
      "stroke-dashoffset": -offset, transform: "rotate(-90 60 60)",
    }));
    offset += share;
  }
  const label = svg("text", { x: 60, y: 66, "text-anchor": "middle" });
  label.textContent = center;
  chart.append(group, label);
  return chart;
}

// Shared chart cards carry consistent headings and structure.
// Chart cards share a title and frame.
function card(title, ...content) {
  const panel = el("article", undefined, "card chart");
  panel.append(el("h3", title), ...content);
  return panel;
}

// Progress bars compare each department against its own total.
// Compare each department against its own total.
function workByDepartment(rows) {
  const list = el("ul", undefined, "bar-list");
  for (const row of rows) {
    const item = el("li");
    const label = `${row.done} / ${row.count} complete`;
    const values = el("div", undefined, "bar-label");
    values.append(el("span", row.label), el("strong", label));
    // Keep exact counts visible even before the animation starts.
    // Keep exact counts visible even while bars animate.
    item.append(values, meter(row.done, row.count, row.label + " completion"));
    list.append(item);
  }
  return rows.length ? list : el("p", "Department progress appears after reports are submitted.");
}

// Render the entire snapshot together to avoid inconsistent totals.
// Render the whole snapshot at once to avoid inconsistent totals.
export function renderStats(stats) {
  const kpis = el("div", undefined, "kpis");
  // Text labels expose every headline value to assistive technology.
  for (const [icon, label, value] of [
    ["▤", "Reports", stats.total], ["!", "Active critical", stats.critical],
    ["✓", "Resolved", stats.resolved], ["●", "Students affected", stats.students],
  ]) {
    const tile = el("div", undefined, "card kpi");
    tile.append(emoji(icon, "kpi-icon"), el("span", label), el("strong", value));
    kpis.append(tile);
  }
  // Include every rank in the legend even on an empty campus.
  // Include every rank in the legend even on an empty campus.
  const legend = el("ul", undefined, "legend");
  const segments = levels.map((priority, index) => {
    const count = stats.priorities.get(priority) ?? 0;
    const row = el("li");
    row.append(chip(priority), el("strong", count));
    legend.append(row);
    return [stats.total ? 100 * count / stats.total : 0, colors[index]];
  });
  const charts = el("div", undefined, "chart-grid");
  // Rank the building list by the actual number of submitted reports.
  // Order buildings by the actual number of submitted reports.
  const hotspots = stats.buildings.sort((left, right) => right.count - left.count);
  charts.append(
    card("Building hotspots", bars(hotspots)),
    card("Priority breakdown", ring(segments, stats.total), legend),
    card("Department progress", workByDepartment(stats.departments)),
    card("Resolution rate", ring([[stats.rate * 100, "var(--grape)"]],
      Math.round(stats.rate * 100) + "%"),
    el("p", `${stats.resolved} of ${stats.total} reports resolved`)),
  );
  target.replaceChildren(kpis, charts);
}

// Loading and service errors remain in the real statistics panel.
export function statsLoading() { loading(target, "Loading campus statistics…"); }
export function statsError(error) { showError(target, error); }
