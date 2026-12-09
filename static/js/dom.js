// Build all report and chart content as nodes with plain text.
export function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

// Create SVG geometry in its namespace so charts render as vectors.
export function svg(tag, attrs = {}) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

export const byId = (id) => document.getElementById(id);
export const steps = ["Open", "In Progress", "Resolved"];
export const levels = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];

// Keep priority labels aligned with the report filters.
const departmentIcons = {
  Electrical: "electrical", Hostel: "hostel", IT: "it", Mess: "mess", Admin: "admin",
  "Anti-Ragging Cell": "shield",
};

// Hide decorative glyphs from the accessibility name.
export function emoji(value, className) {
  const node = el("span", value, className);
  node.setAttribute("aria-hidden", "true");
  return node;
}

// Constrain image loading to bundled, same-origin artwork.
export function img(file, alt, width, height) {
  const node = el("img");
  node.src = "/static/img/" + file + ".svg";
  node.alt = alt;
  node.width = width;
  node.height = height;
  return node;
}

export function chip(priority) {
  const tag = el("span", undefined, "chip " + priority.toLowerCase());
  tag.textContent = priority;
  return tag;
}

// The adjacent department name already identifies the icon.
export function department(name) {
  const tag = el("span", undefined, "department");
  tag.append(img("icons/" + (departmentIcons[name] || "admin"), "", 26, 26), document.createTextNode(name));
  return tag;
}

export function affected(count) {
  // Adjacent text conveys the metric when the avatar decoration is hidden.
  const node = el("p", undefined, "muted");
  const unit = count === 1 ? "student" : "students";
  node.append(emoji("👤👤", "avatar"), document.createTextNode(`${count} ${unit} affected`));
  return node;
}

// Native progress meters expose their range and current value to assistive technology.
export function meter(value, maximum, label) {
  const progress = el("progress");
  progress.max = maximum;
  progress.value = value;
  progress.setAttribute("aria-label", label);
  return progress;
}

// Dynamic actions stay independent from any nearby form submit.
export function button(label, action) {
  const control = el("button", label, "pill secondary");
  control.type = "button";
  control.addEventListener("click", () => action(control));
  return control;
}

// Give in-place errors an announcement without taking keyboard focus.
export function showError(target, error) {
  const item = el("p", error.message, "error");
  item.setAttribute("role", "alert");
  target.replaceChildren(item);
}

// Each form keeps its original button and live result region during async work.
export function handleSubmit(form, start, work, failure) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector("button[type=submit]");
    submit.disabled = true;
    start();
    try {
      await work(new FormData(form));
    } catch (error) {
      failure(error);
    } finally {
      submit.disabled = false;
    }
  });
}
