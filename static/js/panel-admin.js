import { api } from "./api.js";
import { el, showError, svg } from "./dom.js";
import {
  confirmAction, field, form, info, kpis, link, localTime, paging, panel, title, values,
} from "./panel-ui.js";

function bars(name, rows, value = (row) => row.count) {
  const chart = el("div");
  const max = Math.max(1, ...rows.map(value));
  for (const row of rows) {
    const bar = el("div", undefined, "portal-bar");
    const label = el("p");
    label.append(el("span", row.label), el("strong", String(value(row))));
    const picture = svg("svg", { viewBox: "0 0 100 8", preserveAspectRatio: "none",
      "aria-hidden": "true" });
    picture.append(svg("rect", { width: 100, height: 8, fill: "var(--spot)" }),
      svg("rect", { width: value(row) / max * 100, height: 8, fill: "var(--grape)" }));
    bar.append(label, picture);
    chart.append(bar);
  }
  if (!rows.length) chart.append(el("p", "No data for this chart yet."));
  return panel(name, chart);
}

export async function adminStats(root, analyticsOnly = false) {
  const data = await api("/panel/admin/stats");
  const count = (state) => data.states.find((row) => row.label === state)?.count || 0;
  root.replaceChildren(title(analyticsOnly ? "Campus analytics" : "Admin dashboard",
    "Live complaint volumes, turnaround and department performance."));
  if (!analyticsOnly) {
    root.append(kpis([
      ["Total complaints", data.total], ["New submissions", count("Submitted")],
      ["Pending review", count("Under Review")], ["Assigned", count("Assigned")],
      ["In progress", count("In Progress")], ["Fixed awaiting confirmation", count("Fixed")],
      ["Closed", count("Closed")], ["Reopened", count("Reopened")],
      ["High or critical", data.high], ["Avg. resolution time",
        data.hours === null ? "—" : data.hours.toFixed(1) + " h"],
      ["Resolution rate", data.rate + "%"], ["Rejected", count("Rejected")],
    ]));
  }
  const grid = el("div", undefined, "portal-chart-grid");
  grid.append(bars("Complaints by category", data.categories),
    bars("Complaints by department", data.departments),
    bars("Status distribution", data.states), bars("Weekly complaints", data.weeks),
    bars("Monthly complaints", data.months),
    bars("Department resolution (%)", data.departments,
      (row) => row.count ? Math.round(100 * row.closed / row.count) : 0),
    bars("Most reported locations", data.locations));
  root.append(grid);
}

export async function departmentsView(root) {
  const rows = await api("/panel/admin/departments");
  root.replaceChildren(title("Departments", "Manage routing and view department resolution counts."));
  function editor(item) {
    const active = field("active", "Active for new assignments", { type: "checkbox" });
    active.querySelector("input").checked = item ? Boolean(item.active) : true;
    return form(item ? "Save department" : "Create department", [
      field("name", "Name", { value: item?.name, required: true, max: 80 }), active,
    ], async (data) => {
      await api("/panel/admin/departments" + (item ? "/" + item.id : ""),
        item ? "PATCH" : "POST", { name: data.get("name"), active: data.has("active") });
      await departmentsView(root);
    });
  }
  root.append(panel("New department", editor()));
  const grid = el("div", undefined, "portal-cards");
  for (const item of rows) {
    const card = el("article", undefined, "card");
    const details = el("details");
    details.append(el("summary", "Edit department"), editor(item));
    card.append(el("h3", item.name), info([["Status", item.active ? "Active" : "Inactive"],
      ["Complaints", item.total], ["Closed", item.closed]]), details);
    grid.append(card);
  }
  root.append(grid);
}

export async function usersView(root) {
  const departments = (await api("/account/registration-departments")).staff || [];
  root.replaceChildren(title("User management", "Review registration and complaint history."));
  const target = el("div");
  let filters = {};
  const controls = form("Search accounts", [
    field("q", "Name, email or campus ID", { max: 120 }),
    field("role", "Role", { choices: [["", "All roles"], ["student", "Student"], ["staff", "Staff"]] }),
    field("department", "Department", {
      choices: [["", "All departments"], ...departments.map((name) => [name, name])],
    }),
  ], async (data) => {
    filters = values(data);
    await load();
  });
  controls.className = "portal-tools";
  root.append(panel(null, controls), target);

  async function load(offset = 0) {
    try {
      const result = await api("/panel/admin/users?" + new URLSearchParams({ ...filters, offset }));
      const grid = el("div", undefined, "portal-cards");
      for (const user of result.items) grid.append(userCard(user, () => load(offset)));
      target.replaceChildren(grid.children.length ? grid : el("p", "No accounts match."),
        paging(offset, result.more, 30, load));
    } catch (error) {
      showError(target, error);
    }
  }
  await load();
}

function userCard(user, update) {
  const card = el("article", undefined, "card");
  const history = el("details");
  const entries = el("div");
  history.append(el("summary", "Complaint history"), entries);
  async function load(offset = 0) {
    try {
      const data = await api(`/panel/admin/users/${user.id}/history?offset=${offset}`);
      const rows = el("ul");
      for (const record of data.items) {
        const row = el("li");
        row.append(link(record.title, "#case/" + record.code), el("span", " · " + record.state));
        rows.append(row);
      }
      entries.replaceChildren(rows.children.length ? rows : el("p", "No complaints."),
        paging(offset, data.more, 30, load));
    } catch (error) {
      showError(entries, error);
    }
  }
  history.addEventListener("toggle", () => { if (history.open) load(); });
  const label = user.active ? "Deactivate account" : "Activate account";
  card.append(el("h3", user.name),
    info([["Email", user.email], ["Campus ID", user.identifier], ["Role", user.role],
      ["Department", user.department], ["Complaints", user.reports],
      ["Status", user.active ? "Active" : "Inactive"]]), history,
    form(label, [], () => confirmAction(label + "?", async () => {
      await api("/panel/admin/users/" + user.id, "PATCH", { active: !user.active });
      await update();
    })));
  return card;
}

export async function settingsView(root) {
  const data = await api("/panel/admin/settings");
  const activity = await api("/panel/admin/activity");
  const records = el("ol", undefined, "portal-timeline");
  for (const entry of activity) {
    const row = el("li");
    row.append(el("strong", entry.action + " · " + entry.target),
      el("small", [localTime(entry.created_at), entry.actor].filter(Boolean).join(" · ")));
    records.append(row);
  }
  root.replaceChildren(title("Settings", "Resolution deadlines and recent administrative activity."),
    panel("Deadline policy", form("Save settings", [
      field("deadline_days", "Days before a new complaint is overdue",
        { type: "number", required: true, value: data.deadline_days }),
    ], async (body, node, status) => {
      const saved = await api("/panel/admin/settings", "PATCH",
        { deadline_days: Number(body.get("deadline_days")) });
      status.textContent = `New and reopened complaints are due in ${saved.deadline_days} days.`;
    })),
    panel("Recent activity", records.children.length ? records : el("p", "No activity yet.")));
}
