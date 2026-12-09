import { button, el, svg } from "./dom.js";

export const states = [
  "Submitted", "Under Review", "Assigned", "In Progress", "Fixed", "Closed", "Rejected", "Reopened",
];
export const priorities = ["LOW", "MEDIUM", "HIGH", "CRITICAL"];
export const categories = [
  "Electrical", "Water and Plumbing", "Classroom Infrastructure", "Internet and IT", "Hostel",
  "Mess and Canteen", "Washroom and Hygiene", "Security", "Cleanliness",
  "Laboratory Equipment", "Other",
];
export const localTime = (value) => value
  ? new Date(value.replace(" ", "T") + "Z").toLocaleString() : "—";

// All dynamic content enters the document through text nodes.
export function link(label, url, primary = false) {
  const node = el("a", label, primary ? "pill primary" : undefined);
  node.href = url;
  return node;
}

export function title(heading, copy) {
  const top = el("header", undefined, "portal-head");
  top.append(el("h1", heading));
  if (copy) top.append(el("p", copy));
  return top;
}

export function panel(heading, ...content) {
  const card = el("section", undefined, "panel");
  if (heading) card.append(el("h2", heading));
  card.append(...content);
  return card;
}

export function field(name, label, options = {}) {
  const block = el("label");
  block.append(document.createTextNode(label));
  let input;
  if (options.choices) {
    input = el("select");
    for (const entry of options.choices) {
      const [value, text] = Array.isArray(entry) ? entry : [entry, entry];
      const option = el("option", text);
      option.value = value;
      input.append(option);
    }
  } else {
    input = el(options.multiline ? "textarea" : "input");
    if (!options.multiline) input.type = options.type || "text";
    if (options.max) input.maxLength = options.max;
    if (options.min) input.minLength = options.min;
    if (options.accept) input.accept = options.accept;
    if (options.autocomplete) input.autocomplete = options.autocomplete;
  }
  input.name = name;
  input.required = Boolean(options.required);
  if (options.value !== undefined) input.value = options.value;
  block.append(input);
  if (options.hint) block.append(el("small", options.hint));
  return block;
}

export function form(label, fields, submit) {
  const node = el("form", undefined, "portal-form");
  const action = el("button", label, "pill primary");
  const status = el("div", undefined, "form-status");
  status.setAttribute("role", "status");
  action.type = "submit";
  node.append(...fields, action, status);
  node.addEventListener("submit", async (event) => {
    event.preventDefault();
    action.disabled = true;
    status.replaceChildren();
    try {
      await submit(new FormData(node), node, status);
    } catch (error) {
      status.replaceChildren(el("p", error.message, "error"));
    } finally {
      action.disabled = false;
    }
  });
  return node;
}

export function values(data) {
  return Object.fromEntries([...data].filter(([, value]) => typeof value === "string" && value)
    .map(([key, value]) => [key, key === "note" ? value.replace(/[\r\n\t]+/g, " ") : value]));
}

export function photo(name = "photo", label = "Photo evidence") {
  return field(name, label, { type: "file", accept: "image/png,image/jpeg",
    hint: "PNG or JPEG, up to 2 MB." });
}

export async function encoded(file) {
  if (!file || !file.size) return undefined;
  if (file.size > 2 * 1024 * 1024) throw new Error("Photos must be 2 MB or smaller.");
  const data = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  // Use chunks to avoid exceeding the browser's argument limit on real photos.
  for (let offset = 0; offset < data.length; offset += 16384) {
    binary += String.fromCharCode(...data.subarray(offset, offset + 16384));
  }
  return btoa(binary);
}

export function info(pairs) {
  const table = el("dl", undefined, "portal-meta");
  for (const [label, value] of pairs) table.append(el("dt", label), el("dd", value ?? "—"));
  return table;
}

export function kpis(items) {
  const grid = el("div", undefined, "portal-kpis");
  for (const [label, value] of items) {
    const card = el("article", undefined, "card portal-kpi");
    card.append(el("span", label), el("strong", value));
    grid.append(card);
  }
  return grid;
}

export function paging(offset, more, size, reload) {
  const group = el("div", undefined, "portal-tools");
  if (offset) group.append(button("Previous", () => reload(Math.max(0, offset - size))));
  if (more) group.append(button("Next", () => reload(offset + size)));
  return group;
}

export function confirmAction(message, work) {
  // Confirmation happens before the write and leaves history on the server.
  if (window.confirm(message)) return work();
}

export function icon(kind) {
  const shapes = {
    home: "M3 11l9-7 9 7v9H3zM9 20v-6h6v6",
    write: "M4 20l4-1L20 7l-3-3L5 16z",
    list: "M8 5h12M8 12h12M8 19h12M4 5h1M4 12h1M4 19h1",
    search: "M15 15l5 5M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0",
    chart: "M4 3v17h17M8 16v-4m5 4V8m5 8V5",
    bell: "M6 16v-5a6 6 0 0 1 12 0v5l2 2H4zm3 5h6",
    user: "M9 8a3 3 0 1 1 6 0 3 3 0 1 1-6 0m-4 12v-2a7 7 0 0 1 14 0v2",
    exit: "M13 4H5v16h8m-2-8h10m-4-4 4 4-4 4",
  };
  const mark = svg("svg", { viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
    "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round",
    "aria-hidden": "true" });
  mark.append(svg("path", { d: shapes[kind] || shapes.list }));
  return mark;
}
