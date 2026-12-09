import { byId } from "./dom.js";

let timer;

export function toast(message) {
  const bubble = byId("toast");
  // Let the newest message remain visible for its full duration.
  clearTimeout(timer);
  bubble.hidden = false;
  // Replace the text after the bubble becomes visible to announce updates.
  byId("toast-message").textContent = message;
  timer = setTimeout(() => { bubble.hidden = true; }, 4200);
}
