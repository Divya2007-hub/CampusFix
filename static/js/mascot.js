import { el, emoji, img } from "./dom.js";

// Keep alternate descriptions tied to the illustration's expression.
const moods = {
  idle: "Kira smiling",
  happy: "Kira smiling",
  worried: "Kira looking concerned",
  sleepy: "Kira sleeping",
};

export function mascot(mood) {
  return img("kira-" + mood, moods[mood], 110, 86);
}

export function setMood(node, mood) {
  // Update the existing mascot to preserve its position in the form.
  node.src = "/static/img/fixie-" + mood + ".svg";
  node.alt = moods[mood];
}

export function loading(target, label) {
  // Announce progress without making the illustration itself a live region.
  const state = el("div", undefined, "loading");
  const sleepy = mascot("sleepy");
  sleepy.className = "sleepy";
  state.setAttribute("role", "status");
  state.append(sleepy, emoji("z z z", "dream"), el("span", label), emoji("", "blob"));
  target.replaceChildren(state);
}

export function empty(target, message, missing = false) {
  // Distinct assets help identify lookup failures and empty filter results.
  const state = el("div", undefined, "empty");
  const picture = missing ? "not-found" : "empty-reports";
  state.append(img(picture, "Bolt looking through a magnifying glass", 110, 86),
    el("p", message));
  target.replaceChildren(state);
}
