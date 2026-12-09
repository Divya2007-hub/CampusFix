import { api } from "./api.js";
import { chip, el, showError, svg } from "./dom.js";
import { field, form, kpis, link, paging, panel, priorities, title, values } from "./panel-ui.js";

export async function campusBoard(root) {
  root.replaceChildren(title("Campus board", "Public status and priority for campus complaints."));
  let filter = {};
  const results = el("div");
  const search = form("Filter reports", [
    field("building", "Building", { max: 60 }),
    field("status", "Status", { choices: [["", "All statuses"], "Open", "In Progress", "Resolved"] }),
    field("priority", "Priority", { choices: [["", "All priorities"], ...priorities] }),
  ], async (data) => {
    filter = values(data);
    await load();
  });
  search.className = "portal-tools";
  root.append(panel(null, search), results);

  async function load(offset = 0) {
    try {
      const rows = await api("/complaints?" + new URLSearchParams({ ...filter, offset, limit: 13 }));
      const cards = el("div", undefined, "portal-cards");
      for (const row of rows.slice(0, 12)) {
        const card = el("article", undefined, "card portal-card");
        card.append(chip(row.priority), el("h3", row.title), el("p", row.building),
          el("p", row.workflow_status || row.status), el("p", row.code || row.tracking_id),
          el("p", row.assigned_department || row.department));
        if (row.public_reporter) card.append(el("small", "Reported by " + row.public_reporter));
        cards.append(card);
      }
      results.replaceChildren(cards.children.length ? cards : el("p", "No reports match."),
        paging(offset, rows.length > 12, 12, load));
    } catch (error) {
      showError(results, error);
    }
  }
  await load();
}

function chart(name, rows) {
  const visual = el("div");
  const max = Math.max(1, ...rows.map((row) => row.count));
  for (const row of rows) {
    const item = el("div", undefined, "portal-bar");
    const label = el("p");
    label.append(el("span", row.label), el("strong", row.count));
    const bar = svg("svg", { viewBox: "0 0 100 8", preserveAspectRatio: "none", "aria-hidden": "true" });
    bar.append(svg("rect", { width: 100, height: 8, fill: "var(--spot)" }),
      svg("rect", { width: 100 * row.count / max, height: 8, fill: "var(--grape)" }));
    item.append(label, bar);
    visual.append(item);
  }
  if (!rows.length) visual.append(el("p", "No reports yet."));
  return panel(name, visual);
}

export async function campusStatistics(root) {
  const data = await api("/dashboard");
  const grid = el("div", undefined, "portal-chart-grid");
  grid.append(chart("Buildings", data.by_building), chart("Departments", data.by_department),
    chart("Priority", data.by_priority));
  root.replaceChildren(title("Campus statistics", "Public statistics from the live complaint board."),
    kpis([["Total", data.total], ["Closed", data.resolved],
      ["Students affected", data.affected_students], ["Resolution rate", data.resolution_rate + "%"]]),
    grid, link("Public homepage", "/"));
}
