import { api } from "./api.js";
import { chip, el, showError } from "./dom.js";
import { toast } from "./toast.js";
import {
  categories, confirmAction, encoded, field, form, info, link, localTime,
  paging, panel, photo, priorities, states, title, values,
} from "./panel-ui.js";

export async function newComplaint(root) {
  root.replaceChildren(title("Report an issue", "Describe what happened and where to find it."));
  const anonymous = field("anonymous", "Hide my name from the public board", { type: "checkbox" });
  anonymous.querySelector("input").checked = true;
  const fields = el("div", undefined, "portal-fields");
  fields.append(
    field("title", "Complaint title", { required: true, min: 3, max: 100 }),
    field("category", "Category", { choices: categories, required: true }),
    field("building", "Campus building", { required: true, min: 2, max: 60 }),
    field("room", "Floor or room number", { max: 160 }),
    field("location", "Specific location", { max: 160 }),
    field("urgency", "Reported urgency", { choices: ["MEDIUM", "LOW", "HIGH", "CRITICAL"] }),
  );
  const compose = form("Submit report", [
    fields, field("description", "Description", { multiline: true, required: true, min: 10,
      max: 1000 }), photo(), anonymous,
  ], async (data) => {
    const body = values(data);
    body.anonymous = data.has("anonymous");
    body.description = body.description.replace(/[\r\n\t]+/g, " ");
    body.photo = await encoded(data.get("photo"));
    const saved = await api("/panel/cases", "POST", body);
    toast(saved.merged ? "Added to an existing complaint." : "Complaint submitted.");
    location.hash = "case/" + saved.tracking_id;
  });
  root.append(panel(null, el("p", "Keep identifying details out of the public description."),
    compose));
}

function rowLink(item) {
  return link("View details · " + item.code, "#case/" + item.code);
}

function cards(items, admin) {
  const group = el("div", undefined, "portal-cards");
  for (const item of items) {
    const card = el("article", undefined, "card portal-card " + item.priority.toLowerCase());
    const pills = el("div", undefined, "labels");
    pills.append(chip(item.priority), el("span", item.state, "portal-state"));
    card.append(pills, el("h3", item.title),
      info([
        ["Category", item.category], ["Location", [item.building, item.room, item.location]
          .filter(Boolean).join(" · ")], ["Department", item.department || "Unassigned"],
        ["Submitted", localTime(item.created_at)], ["Updated", localTime(item.updated_at)],
        ...(admin ? [["Reporter", item.reporter
          ? `${item.reporter} · ${item.reporter_role}` : "Earlier or guest report"]] : []),
        ["Latest update", item.latest_update],
      ]), rowLink(item));
    group.append(card);
  }
  return group;
}

function table(items) {
  const wrap = el("div", undefined, "portal-table-wrap");
  const grid = el("table", undefined, "portal-table");
  const head = el("thead");
  const headings = el("tr");
  for (const text of ["Complaint", "Reporter", "Category / location", "Department",
                      "Priority / status", "Dates", "Action"]) {
    const th = el("th", text);
    th.scope = "col";
    headings.append(th);
  }
  head.append(headings);
  const body = el("tbody");
  for (const item of items) {
    const tr = el("tr");
    const priority = el("td");
    priority.append(chip(item.priority), el("p", item.state));
    const action = el("td");
    action.append(rowLink(item));
    tr.append(el("td", `${item.code} · ${item.title}`),
      el("td", item.reporter ? `${item.reporter} · ${item.reporter_role}` : "Guest report"),
      el("td", [item.category, item.building, item.room, item.location].filter(Boolean).join(" · ")),
      el("td", item.department || "Unassigned"), priority,
      el("td", `Submitted ${localTime(item.created_at)} · Updated ${localTime(item.updated_at)}`),
      action);
    body.append(tr);
  }
  grid.append(head, body);
  wrap.append(grid);
  return wrap;
}

export async function listCases(root, user, state = "", label = "") {
  const admin = user.role === "admin";
  root.replaceChildren(title(label || (admin ? "All complaints" : "My complaints")));
  const departments = await api("/account/departments");
  const target = el("div");
  let filters = { state };
  let loadVersion = 0;
  const controls = form("Apply filters", [
    field("q", "Search by title, tracking ID or building", { max: 120 }),
    field("state", "Status", { choices: [["", "All statuses"], ...states], value: state }),
    field("category", "Category", { choices: [["", "All categories"], ...categories] }),
    field("priority", "Priority", { choices: [["", "All priorities"], ...priorities] }),
    field("department", "Department", {
      choices: [["", "All departments"], ...departments.map((d) => [d.id, d.name])],
    }),
    field("sort", "Sort", { choices: [["recent", "Recently updated"], ["oldest", "Oldest"],
      ["priority", "Highest priority"]] }),
    ...(admin ? [field("view", "View", { choices: [["table", "Table"], ["cards", "Cards"]] })] : []),
  ], async (data) => {
    filters = values(data);
    await load();
  });
  controls.className = "portal-tools";
  root.append(panel(null, controls), target);

  async function load(offset = 0) {
    const request = ++loadVersion;
    target.replaceChildren(el("p", "Loading complaints…", "loading"));
    const { view, ...filter } = filters;
    const query = new URLSearchParams({ ...filter, offset, scope: admin ? "admin" : "mine" });
    if (!query.get("state")) query.delete("state");
    try {
      const result = await api("/panel/cases?" + query);
      if (request !== loadVersion) return;
      const content = result.items.length
        ? (admin && view !== "cards" ? table(result.items) : cards(result.items, admin))
        : el("p", "No complaints match these filters.", "empty");
      target.replaceChildren(content, paging(offset, result.more, 20, load));
    } catch (error) {
      if (request === loadVersion) showError(target, error);
    }
  }
  await load();
}

function history(data) {
  const timeline = el("ol", undefined, "portal-timeline");
  for (const entry of data.events) {
    const marker = el("li");
    marker.append(el("strong", `${entry.action} · ${entry.state}`),
      el("small", [localTime(entry.created_at), entry.actor].filter(Boolean).join(" · ")));
    if (entry.note) marker.append(el("p", entry.note));
    timeline.append(marker);
  }
  return timeline;
}

function evidence(item) {
  if (!item.files.length) return panel("Evidence", el("p", "No photos have been uploaded."));
  const pictures = el("div", undefined, "portal-attachments");
  for (const record of item.files) {
    const figure = el("figure");
    const image = el("img");
    image.src = `/api/panel/cases/${item.code}/photos/${record.id}`;
    image.alt = record.kind === "repair" ? "Repair evidence" : "Photo attached to the complaint";
    image.loading = "lazy";
    figure.append(image, el("figcaption", image.alt));
    pictures.append(figure);
  }
  return panel("Evidence", pictures);
}

const actions = {
  Submitted: [["review", "Accept for review"]],
  "Under Review": [["assign", "Assign to department"], ["reject", "Reject complaint"]],
  Assigned: [["begin", "Mark in progress"], ["assign", "Reassign department"]],
  "In Progress": [["fix", "Mark as fixed"], ["repair_evidence", "Upload repair evidence"]],
  Fixed: [["close", "Close with a reason"], ["reopen", "Reopen complaint"],
    ["repair_evidence", "Upload repair evidence"]],
  Closed: [["reopen", "Reopen complaint"]],
  Rejected: [["reopen", "Reopen complaint"]],
  Reopened: [["review", "Return to review"], ["reject", "Reject complaint"]],
};

async function adminActions(item, refresh) {
  const departments = await api("/account/departments");
  const group = el("div", undefined, "portal-tools");
  const container = panel("Review actions");
  const actionsForState = [...actions[item.state]];
  if (!["Closed", "Rejected"].includes(item.state)) {
    actionsForState.push(["note", "Add progress update"], ["priority", "Set priority"],
      ["request_information", "Request more information"]);
  }
  for (const [action, label] of actionsForState) {
    const details = el("details");
    const fields = [];
    if (action === "assign") fields.push(field("department_id", "Assign department", {
      choices: [["", "Choose a department"], ...departments.map((d) => [d.id, d.name])],
      required: true,
    }));
    if (action === "priority") fields.push(field("priority", "Priority", {
      choices: priorities, value: item.priority,
    }));
    if (["fix", "repair_evidence"].includes(action)) fields.push(photo("photo", "Repair photo"));
    fields.push(field("note", "Remarks", { multiline: true, max: 800,
      required: ["close", "reject", "reopen", "note", "request_information"].includes(action) }));
    const editor = form(label, fields, async (data) => {
      const body = { ...values(data), action, photo: await encoded(data.get("photo")) };
      if (body.department_id) body.department_id = Number(body.department_id);
      const commit = async () => {
        await api(`/panel/cases/${item.code}/admin`, "POST", body);
        toast("Complaint updated.");
        await refresh();
      };
      if (["close", "reject", "reopen"].includes(action)) await confirmAction(label + "?", commit);
      else await commit();
    });
    details.append(el("summary", label), editor);
    group.append(details);
  }
  container.append(group);
  return container;
}

function reporterActions(item, refresh) {
  const section = panel("Your response");
  const submit = (action) => async (data) => {
    await api(`/panel/cases/${item.code}/reply`, "POST", {
      ...values(data), action, photo: await encoded(data.get("photo")),
    });
    toast(action === "confirm" ? "Resolution confirmed." : "Response sent.");
    await refresh();
  };
  if (item.can_confirm) {
    section.append(el("p", "Has the issue been fixed?", "portal-warning"));
    section.append(form("Yes, confirm and close", [], (...args) =>
      confirmAction("Confirm this repair and close the complaint?", () => submit("confirm")(...args)),
    ));
    const dispute = el("details");
    dispute.append(el("summary", "No, the issue still exists"), form("Reopen complaint", [
      field("note", "What still needs fixing?", { multiline: true, required: true, min: 3, max: 800 }),
      photo(),
    ], submit("dispute")));
    section.append(dispute);
  }
  if (!["Closed", "Rejected"].includes(item.state)) {
    const clarification = el("details");
    clarification.append(el("summary", "Add information"), form("Send update", [
      field("note", "Additional information", { multiline: true, required: true, min: 3, max: 800 }),
      photo(),
    ], submit("information")));
    section.append(clarification);
  } else {
    section.append(el("p", "This complaint has finished its review."));
  }
  return section;
}

export async function complaint(root, user, code) {
  const item = await api("/panel/cases/" + encodeURIComponent(code));
  const section = title(item.title, item.code + " · " + item.state);
  section.append(chip(item.priority));
  const overview = panel("Complaint details", el("p", item.description), info([
    ["Category", item.category], ["Building", item.building], ["Room", item.room],
    ["Location", item.location], ["Reported urgency", item.urgency],
    ["Assigned department", item.department || "Unassigned"], ["Submitted", localTime(item.created_at)],
    ["Resolution deadline", localTime(item.deadline)], ["Affected students", item.affected_students],
  ]));
  if (item.reporters) {
    overview.append(el("h3", "Reporter information", "portal-section-title"));
    for (const person of item.reporters) overview.append(info([
      ["Name", person.name], ["Campus ID", person.identifier], ["Email", person.email],
      ["Role", person.role], ["Public anonymity", person.anonymous ? "Hidden" : "Not requested"],
    ]));
    if (!item.reporters.length) overview.append(el("p", "This report predates account-based reporting."));
  }
  const refresh = () => complaint(root, user, code);
  const controls = user.role === "admin" ? await adminActions(item, refresh) :
    reporterActions(item, refresh);
  root.replaceChildren(section, overview, panel("Status history", history(item)),
    evidence(item), controls);
}
