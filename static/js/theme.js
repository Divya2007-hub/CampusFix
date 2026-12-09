import { byId } from "./dom.js";
import { read, write } from "./storage.js";

// Store a validated theme separately from the previous visual design.
const key = "campusfix-theme";
const theme = byId("theme");
let choice = read(key, (value) => value === "dark" || value === "light", "light");

function apply() {
  const dark = choice === "dark";
  document.documentElement.dataset.theme = choice;
  theme.textContent = "Night Mode";
  // Expose the toggle's state independently of the sun or moon.
  theme.setAttribute("aria-pressed", String(dark));
}

export function initTheme() {
  apply();
  theme.addEventListener("click", () => {
    choice = choice === "dark" ? "light" : "dark";
    apply();
    // Persist the chosen appearance when storage is available.
    if (!write(key, choice)) theme.title = "Theme is saved for this visit only";
  });
}
