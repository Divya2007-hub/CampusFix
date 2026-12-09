import { byId, el, showError } from "./dom.js";
import { initTheme } from "./theme.js";
import { initReport } from "./report.js";
import { initTrack, lookUp } from "./track.js";
import { initBoard, loadBoard } from "./board.js";
import { campusStats, renderStats, statsError, statsLoading } from "./stats.js";

const tabs = [...document.querySelectorAll(".tabs a")];
const activity = byId("report-activity");
const progress = byId("campus-progress");
let revision = 0;

// The overview uses the same live counts as the statistics screen.
function renderOverview(stats) {
  const list = el("dl", undefined, "overview-counts");
  for (const [label, count] of [
    ["Open", stats.total - stats.working - stats.resolved],
    ["In progress", stats.working], ["Resolved", stats.resolved],
  ]) {
    list.append(el("dt", label), el("dd", count));
  }
  activity.replaceChildren(list);
  progress.replaceChildren(el("p", `${stats.students} students affected`),
    el("p", stats.total ? `${Math.round(stats.rate * 100)}% resolution rate` :
      "Resolution data appears after the first report."));
}

async function refresh() {
  const request = ++revision;
  if (!byId("dashboard").hidden) statsLoading();
  try {
    const stats = await campusStats();
    // Ignore older requests if the user moves between views quickly.
    if (request !== revision) return;
    renderOverview(stats);
    if (!byId("dashboard").hidden) renderStats(stats);
  } catch (error) {
    if (request !== revision) return;
    showError(activity, error);
    progress.replaceChildren();
    if (!byId("dashboard").hidden) statsError(error);
  }
}

// Keep deep links and browser history working with the existing section IDs.
function selectView() {
  const requested = location.hash.slice(1);
  const active = tabs.some((tab) => tab.hash.slice(1) === requested) ? requested : "home";
  for (const tab of tabs) {
    const id = tab.hash.slice(1);
    byId(id).hidden = id !== active;
    if (id === active) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  if (active === "board") loadBoard();
  if (active === "home" || active === "dashboard") refresh();
}

initTheme();
initTrack();
initReport((code) => {
  location.hash = "track";
  selectView();
  lookUp(code);
});
initBoard();
window.addEventListener("hashchange", selectView);

// Skip directly to main without changing the selected view.
document.querySelector(".skip").addEventListener("click", (event) => {
  event.preventDefault();
  byId("main").focus();
});
selectView();
