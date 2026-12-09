import { api } from "./api.js";
import { byId, button, el, showError } from "./dom.js";
import { initTheme } from "./theme.js";
import { loginView } from "./panel-login.js";
import { complaint, listCases, newComplaint } from "./panel-cases.js";
import { adminStats, departmentsView, settingsView, usersView } from "./panel-admin.js";
import { campusBoard, campusStatistics } from "./panel-campus.js";
import { field, form, icon, info, kpis, link, localTime, paging, panel, title } from "./panel-ui.js";

const work = byId("workspace");
const navigation = byId("portal-nav");
const staffNav = [
  ["overview", "Overview", "home"], ["report", "Report an issue", "write"],
  ["complaints", "My complaints", "list"], ["track", "Track complaint", "search"],
  ["board", "Campus board", "list"], ["stats", "Statistics", "chart"],
  ["notifications", "Notifications", "bell"], ["profile", "My profile", "user"],
];
const adminNav = [
  ["dashboard", "Dashboard", "home"], ["complaints", "All complaints", "list"],
  ["pending", "Pending reviews", "search"], ["working", "In progress", "list"],
  ["fixed", "Fixed complaints", "list"], ["reopened", "Reopened complaints", "list"],
  ["departments", "Departments", "list"], ["users", "User management", "user"],
  ["analytics", "Analytics", "chart"], ["notifications", "Notifications", "bell"],
  ["settings", "Settings", "list"],
];
const queues = { pending: ["Submitted", "Pending reviews"], working: ["In Progress", "In progress"],
  fixed: ["Fixed", "Fixed complaints"], reopened: ["Reopened", "Reopened complaints"] };
let user;
let unread = 0;
let revision = 0;

function renderNav(active) {
  navigation.replaceChildren();
  const admin = user.role === "admin";
  for (const [route, name, image] of admin ? adminNav : staffNav) {
    const text = route === "notifications" && unread ? `${name} (${unread})` : name;
    const navLink = link(text, "#" + route);
    navLink.prepend(icon(image));
    if (route === active) navLink.setAttribute("aria-current", "page");
    navigation.append(navLink);
  }
  const logout = button("Sign out", async () => {
    try {
      await api("/account/logout", "POST");
      location.replace("/login");
    } catch (error) {
      showError(work, error);
    }
  });
  logout.className = "";
  logout.prepend(icon("exit"));
  navigation.append(logout);
  navigation.hidden = false;
}

async function updateUnread() {
  const current = (await api("/panel/notices")).unread;
  if (current === unread) return;
  unread = current;
  renderNav(location.hash.slice(1) || (user.role === "admin" ? "dashboard" : "overview"));
}

async function poll() {
  if (document.hidden) return;
  try {
    await updateUnread();
    const route = location.hash.slice(1) || (user.role === "admin" ? "dashboard" : "overview");
    const root = work.querySelector(".portal-view");
    if (root && ["dashboard", "overview", "analytics"].includes(route)) await browse(root, route);
  } catch (error) {
    if (error.status === 401) location.replace("/login");
    else byId("portal-role").title = error.message;
  }
}

async function overview(root) {
  const data = await api("/panel/profile/stats");
  const count = (...states) => data.personal.reduce((total, row) =>
    total + (states.includes(row.state) ? row.count : 0), 0);
  const total = data.personal.reduce((sum, row) => sum + row.count, 0);
  const closed = count("Closed");
  const recent = el("ul");
  for (const report of data.recent) {
    const item = el("li");
    item.append(link(report.title, "#case/" + report.code), el("span", " · " + report.state));
    recent.append(item);
  }
  const improvements = el("ul");
  for (const report of data.improvements) {
    improvements.append(el("li", `${report.title} · ${report.building}`));
  }
  const notices = el("ul");
  for (const notice of data.notices) notices.append(el("li", notice.message));
  root.replaceChildren(title("Overview", "Your campus reports and recent outcomes."),
    kpis([["Total submitted", total],
      ["Pending", count("Submitted", "Under Review", "Assigned", "Reopened")],
      ["In progress", count("In Progress")], ["Fixed", count("Fixed")], ["Closed", closed],
      ["Personal resolution rate", total ? Math.round(100 * closed / total) + "%" : "0%"]]),
    panel("Recent complaint activity", recent.children.length ? recent : el("p", "No reports yet.")),
    panel("Notifications", notices.children.length ? notices : el("p", "No notifications yet."),
      link("View notifications", "#notifications")),
    panel("Recent campus improvements",
      improvements.children.length ? improvements : el("p", "Closed complaints will appear here.")));
}

function tracking(root) {
  const result = el("div");
  root.replaceChildren(title("Track complaint", "Find a report by its existing CampusFix tracking ID."));
  root.append(panel(null, form("Track complaint", [
    field("code", "Tracking ID", { required: true, max: 9 }),
  ], async (data) => {
    const code = String(data.get("code")).trim().toUpperCase();
    if (!/^CF-[2-9A-HJ-NP-Z]{6}$/.test(code)) throw new Error("Enter a valid CampusFix tracking ID.");
    try {
      await api("/panel/cases/" + code);
      location.hash = "case/" + code;
    } catch (error) {
      if (error.status !== 404) throw error;
      const report = await api("/complaints/" + code);
      const timeline = el("ol", undefined, "portal-timeline");
      for (const stage of report.timeline || []) {
        const point = el("li");
        point.append(el("strong", stage.state), el("small", localTime(stage.created_at)));
        timeline.append(point);
      }
      result.replaceChildren(panel(report.title, info([["Tracking ID", code],
        ["Status", report.workflow_status || report.status],
        ["Department", report.assigned_department || report.department],
        ["Submitted", localTime(report.created_at)]]), timeline));
    }
  })), result);
}

async function notifications(root, offset = 0) {
  const data = await api("/panel/notices?offset=" + offset);
  unread = data.unread;
  renderNav("notifications");
  root.replaceChildren(title("Notifications", `${data.unread} unread`));
  if (!data.items.length) root.append(panel(null, el("p", "No notifications yet.")));
  for (const item of data.items) {
    const card = el("article", undefined, "card" + (item.seen ? "" : " notice-new"));
    card.append(el("p", item.message), el("small", localTime(item.created_at)));
    if (item.code) card.append(link("Open complaint", "#case/" + item.code));
    if (!item.seen) card.append(form("Mark as read", [], async () => {
      await api(`/panel/notices/${item.id}/read`, "POST");
      await notifications(root, offset);
    }));
    root.append(card);
  }
  root.append(paging(offset, data.more, 30, (page) => notifications(root, page)));
}

function profile(root) {
  root.replaceChildren(title("My profile"), panel("Campus account",
    info([["Email", user.email], ["Campus ID", user.identifier], ["Role", user.role],
      ["Department", user.department]]),
    form("Save name", [field("name", "Full name", { value: user.name, required: true, max: 80 })],
      async (data, node, status) => {
        user = await api("/panel/profile", "PATCH", { name: data.get("name") });
        status.textContent = "Profile updated.";
      })));
}

async function browse(root, route) {
  if (route.startsWith("case/")) return complaint(root, user, route.slice(5));
  if (route === "notifications") return notifications(root);
  if (route === "complaints") return listCases(root, user);
  if (user.role === "admin") {
    if (route in queues) return listCases(root, user, ...queues[route]);
    if (route === "departments") return departmentsView(root);
    if (route === "users") return usersView(root);
    if (route === "settings") return settingsView(root);
    return adminStats(root, route === "analytics");
  }
  if (route === "report") return newComplaint(root);
  if (route === "track") return tracking(root);
  if (route === "profile") return profile(root);
  if (route === "board") return campusBoard(root);
  if (route === "stats") return campusStatistics(root);
  return overview(root);
}

async function render() {
  const request = ++revision;
  const route = location.hash.slice(1) || (user.role === "admin" ? "dashboard" : "overview");
  renderNav(route);
  const root = el("div", undefined, "portal-view");
  work.replaceChildren(root);
  root.append(el("p", "Loading your workspace…", "loading"));
  try {
    await browse(root, route);
  } catch (error) {
    if (request !== revision) return;
    if (error.status === 401) location.replace("/login");
    else showError(root, error);
  }
}

async function start() {
  initTheme();
  document.querySelector(".skip").addEventListener("click", (event) => {
    event.preventDefault();
    work.focus();
  });
  try {
    user = await api("/account/me");
  } catch (error) {
    if (error.status !== 401) return showError(work, error);
    if (location.pathname !== "/login") {
      location.replace("/login");
      return;
    }
    try {
      await loginView(work);
    } catch (failure) {
      showError(work, failure);
    }
    return;
  }
  const expected = user.role === "admin" ? "/admin" : "/panel";
  if (location.pathname !== expected) {
    location.replace(expected + location.hash);
    return;
  }
  byId("portal-role").textContent = user.role === "admin" ? "Admin panel" : "Student & Staff panel";
  window.addEventListener("hashchange", render);
  await render();
  setInterval(poll, 20_000);
  try {
    await updateUnread();
  } catch (error) {
    byId("portal-role").title = error.message;
  }
}
start();
