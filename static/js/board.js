import { api } from "./api.js";
import { affected, byId, chip, department, el, showError } from "./dom.js";
import { empty, loading } from "./mascot.js";

const form = byId("filters");
const list = byId("complaints");
const pageSize = 12;
let offset = 0;
let version = 0;
// Store the last applied filters so in-flight changes cannot alter pagination.
let activeFilters = new FormData(form);

function renderCard(item, index) {
  const card = el("article", undefined, "card board-card " + item.priority.toLowerCase());
  // Use a CSS property so motion preferences still govern the stagger.
  card.style.setProperty("--order", index);
  const labels = el("div", undefined, "labels");
  labels.append(chip(item.priority), el("span", item.workflow_status || item.status, "state"));
  card.append(labels, el("h3", item.title), el("p", item.description, "description"),
    department(item.assigned_department || item.department), el("p", item.building + " · " + item.tracking_id, "muted"),
    affected(item.affected_students));
  if (item.public_reporter) card.append(el("p", "Reported by " + item.public_reporter, "muted"));
  return card;
}

export async function loadBoard() {
  const current = ++version;
  const status = byId("board-status");
  const previous = byId("previous");
  const next = byId("next");
  previous.hidden = next.hidden = true;
  status.textContent = "";
  loading(list, "Loading campus reports…");
  // Request an extra item to know whether a next page exists.
  const query = new URLSearchParams({ limit: pageSize + 1, offset });
  for (const [name, value] of activeFilters) {
    if (value.trim()) query.set(name, value.trim());
  }
  try {
    const items = await api("/complaints?" + query);
    // Ignore late responses after a user changes pages or filters.
    if (current !== version) return;
    // A status change can remove the last item on the current page.
    if (!items.length && offset) {
      offset = Math.max(0, offset - pageSize);
      return loadBoard();
    }
    if (!items.length) {
      empty(list, "No reports match these filters.");
      return;
    }
    const rows = items.slice(0, pageSize);
    list.replaceChildren(...rows.map(renderCard));
    status.textContent = "Showing reports " + (offset + 1) + "–" + (offset + rows.length);
    // Hide navigation when its destination does not contain results.
    previous.hidden = offset === 0;
    next.hidden = items.length <= pageSize;
  } catch (error) {
    if (current === version) showError(list, error);
  }
}

export function initBoard() {
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    // Apply the entire form together from the first page.
    activeFilters = new FormData(form);
    offset = 0;
    loadBoard();
  });
  // Keep pagination controls wired through the normal loading path.
  for (const [id, step] of [["previous", -pageSize], ["next", pageSize]]) {
    byId(id).addEventListener("click", () => {
      offset = Math.max(0, offset + step);
      loadBoard();
    });
  }
}
