import { api } from "./api.js";
import {
  byId, chip, department, el, emoji, handleSubmit, showError, steps,
} from "./dom.js";
import { empty, loading, mascot } from "./mascot.js";

// Keep lookup results near the search input.
// Keep lookup results near the search input.
const form = byId("track-form");
const result = byId("tracking-result");

function path(item) {
  const list = el("ol", undefined, "report-timeline");
  const dates = [item.created_at, item.started_at, item.resolved_at];
  // The status timeline follows the same order as its semantic list.
  for (const [index, step] of steps.entries()) {
    const date = dates[index];
    const current = item.status === step;
    const entry = el("li");
    const node = el("div", undefined, date ? "path-node done" : "path-node");
    // The current step uses Kira rather than a locked or completed glyph.
    // The current step uses Kira alongside the dated caption.
    if (current) {
      entry.setAttribute("aria-current", "step");
      node.append(mascot(step === "Resolved" ? "happy" : "idle"));
    } else {
      node.append(emoji(date ? "✓" : "·"));
    }
    const caption = el("div", undefined, "path-caption");
    const label = date ? new Date(date.replace(" ", "T") + "Z").toLocaleString() : "Pending";
    caption.append(el("strong", step), el("small", label));
    entry.append(node, caption);
    list.append(entry);
  }
  return list;
}

export function initTrack() {
  handleSubmit(form, () => loading(result, "Finding your report…"), async (data) => {
    const code = data.get("tracking_id").trim().toUpperCase();
    // Preserve the public ID format when turning a search into an API path.
    if (!/^CF-[2-9A-HJ-NP-Z]{6}$/.test(code)) {
      throw new Error("Enter a tracking ID in the format CF-7K4P9X.");
    }
    form.elements.tracking_id.value = code;
    // Render the path from the status in the returned report.
    // Render the path using the status from the returned report.
    const item = await api("/complaints/" + code);
    const scroll = el("article", undefined, "ticket");
    const body = el("div", undefined, "ticket-body");
    body.append(el("h3", item.title), chip(item.priority), el("p", item.building),
      department(item.assigned_department || item.department), path(item));
    scroll.append(el("p", item.tracking_id, "ticket-band"), body);
    result.replaceChildren(scroll);
  }, (error) => {
    // Reserve the missing-report illustration for an actual 404 response.
    if (error.status === 404) empty(result, "No report was found for that tracking ID.", true);
    else showError(result, error);
  });
}

// Receipt links can fill and submit the same accessible search form.
export function lookUp(code) {
  form.elements.tracking_id.value = code;
  requestAnimationFrame(() => form.requestSubmit());
}
