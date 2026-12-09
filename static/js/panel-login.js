import { api } from "./api.js";
import { button, el } from "./dom.js";
import { field, form, link, panel, title, values } from "./panel-ui.js";

function credential() {
  const wrapper = el("div");
  const control = field("passphrase", "Passphrase", {
    type: "password", min: 12, max: 128, required: true, autocomplete: "current-password",
  });
  const input = control.querySelector("input");
  const toggle = button("Show passphrase", (node) => {
    input.type = input.type === "password" ? "text" : "password";
    node.textContent = input.type === "password" ? "Show passphrase" : "Hide passphrase";
    node.setAttribute("aria-pressed", String(input.type === "text"));
  });
  toggle.setAttribute("aria-pressed", "false");
  wrapper.append(control, toggle);
  return wrapper;
}

export async function loginView(container) {
  const auth = el("div", undefined, "portal-auth");
  auth.append(title("Sign in to CampusFix", "Track your reports or manage campus resolutions."));
  const departments = await api("/account/departments");
  const setup = await api("/account/setup");
  const fields = () => [
    field("email", "Campus email", { type: "email", required: true, max: 150 }),
    credential(),
  ];
  const identity = () => [
    field("name", "Full name", { required: true, min: 2, max: 80 }),
    field("identifier", "Enrollment number or staff ID", { required: true, min: 2, max: 40 }),
  ];
  function finish(mode) {
    return async (data, node) => {
      const body = values(data);
      if (body.department_id) body.department_id = Number(body.department_id);
      // Clear the value even on rejection so an abandoned form holds no passphrase.
      node.elements.passphrase.value = "";
      const user = await api("/account/" + mode, "POST", body);
      location.replace(user.role === "admin" ? "/admin" : "/panel" + location.hash);
    };
  }
  auth.append(panel("Account sign-in", form("Sign in", fields(), finish("login"))));
  const register = el("details");
  register.append(el("summary", "Create a student or staff account"), form("Register", [
    ...identity(), field("role", "Account type", { choices: [["student", "Student"], ["staff", "Staff"]] }),
    field("department_id", "Department", {
      choices: [["", "Choose a department"], ...departments.map((d) => [d.id, d.name])],
      required: true,
    }), ...fields(),
  ], finish("register")));
  auth.append(panel(null, register));
  if (setup.available) {
    const initial = el("details");
    initial.append(el("summary", "Create the first administrator"),
      form("Create administrator", [...identity(), ...fields()], finish("setup")));
    auth.append(panel(null, initial));
  }
  auth.append(link("Return to CampusFix", "/"));
  container.replaceChildren(auth);
}
