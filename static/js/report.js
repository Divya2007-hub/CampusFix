import { api } from "./api.js";
import { affected, button, byId, chip, department, el, handleSubmit, showError } from "./dom.js";
import { loading, mascot, setMood } from "./mascot.js";
import { toast } from "./toast.js";

const form = byId("report-form");
const receipt = byId("receipt");
// Keep the form reaction separate from the mascot on a submitted ticket.
const face = byId("report-mascot");

// Disable a hidden contact control so it cannot submit stale private text.
function syncReport() {
  const { anonymous, contact, description } = form.elements;
  byId("contact-field").hidden = anonymous.checked;
  contact.disabled = anonymous.checked;
  contact.required = !anonymous.checked;
  if (anonymous.checked) contact.value = "";
  // Keep the counter numeric as its color changes near the limit.
  const count = description.value.length;
  // Keep the counter numeric as its color changes near the limit.
  const counter = byId("counter");
  counter.textContent = count + " / 1000";
  counter.classList.toggle("near", count >= 750 && count < 925);
  counter.classList.toggle("limit", count >= 925);
}

// Preserve a selectable tracking ID if clipboard permission is unavailable.
function copyButton(code) {
  return button("Copy tracking ID", async (control) => {
    try {
      await navigator.clipboard.writeText(code);
      control.textContent = "Copied! ✨";
      toast("Tracking ID copied.");
    } catch {
      toast("Select and copy the Tracking ID on the receipt.");
    }
  });
}

function renderTicket(item, onTrack) {
  const ticket = el("article", undefined, "ticket");
  const body = el("div", undefined, "ticket-body");
  // Group copy and tracking actions immediately below the ticket details.
  const bodyActions = el("div", undefined, "actions");
  const critical = item.priority === "CRITICAL";
  const jump = el("a", "Track this report", "pill secondary");
  jump.href = "#track";
  jump.addEventListener("click", () => onTrack(item.tracking_id));
  bodyActions.append(copyButton(item.tracking_id), jump);

  // State the priority without implying an external notification.
  const reaction = el("div", undefined, "ticket-message");
  const message = critical ? "This report is marked critical."
    : "Use your tracking ID to check for updates.";
  reaction.append(mascot(critical ? "worried" : "happy"), el("p", message));
  const label = item.merged ? "Added to an existing report" : "Report submitted";
  ticket.append(el("p", label, "ticket-band"), body);
  const routing = el("div");
  routing.append(department(item.department));
  body.append(el("h3", item.tracking_id), chip(item.priority), routing,
    affected(item.affected_students), bodyActions, reaction);
  receipt.replaceChildren(ticket);
}

export function initReport(onTrack) {
  let typing;
  form.addEventListener("input", () => {
    syncReport();
    setMood(face, "happy");
    // Return Kira to idle after typing stops.
    clearTimeout(typing);
    typing = setTimeout(() => setMood(face, "idle"), 1200);
  });
  syncReport();
  handleSubmit(form, () => loading(receipt, "Submitting your report…"), async (data) => {
    // Stop the idle timer before entering the submitting state.
    clearTimeout(typing);
    // Map the native form fields back to the existing API contract.
    const payload = Object.fromEntries(data);
    payload.anonymous = form.elements.anonymous.checked;
    // Convert pasted line breaks to spaces before the API validates them.
    payload.description = payload.description.replace(/[\r\n\t]+/g, " ");
    if (!payload.contact) delete payload.contact;
    const item = await api("/complaints", "POST", payload);
    renderTicket(item, onTrack);
    form.reset();
    syncReport();
    setMood(face, "idle");
    toast(item.merged ? "Added to an existing report." : "Your report was submitted.");
  }, (error) => showError(receipt, error));
}
