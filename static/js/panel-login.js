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
  const departments = await api("/account/registration-departments");
  const setup = await api("/account/setup");
  const accessCode = () => field("admin_access_code", "Admin access code", {
    type: "password", min: 1, max: 256, required: true, autocomplete: "off",
  });
  const fields = () => [
    field("email", "Campus email", { type: "email", required: true, max: 150 }),
    credential(),
  ];
  const identity = () => [
    field("name", "Full name", { required: true, min: 2, max: 80 }),
    field("identifier", "Enrollment number or staff ID", { required: true, min: 2, max: 40 }),
  ];
  const options = (role) => [["", "Choose a department"],
    ...(departments[role] || departments.student || []).map((name) => [name, name])];
  function departmentField(role) {
    return field("department", "Department", { choices: options(role), required: true });
  }
  function finish(mode) {
    return async (data, node) => {
      const body = values(data);
      // Clear the value even on rejection so an abandoned form holds no passphrase.
      node.elements.passphrase.value = "";
      if (node.elements.admin_access_code) node.elements.admin_access_code.value = "";
      const user = await api("/account/" + mode, "POST", body);
      location.replace(user.role === "admin" ? "/admin" : "/panel" + location.hash);
    };
  }
  auth.append(panel("Account sign-in", form("Sign in", fields(), finish("login"))));
  const roleControl = field("role", "Account type", {
    choices: [["student", "Student"], ["staff", "Staff"], ["admin", "Admin"]], required: true,
  });
  const roleSelect = roleControl.querySelector("select");
  const departmentControl = departmentField(roleSelect.value);
  const departmentSelect = departmentControl.querySelector("select");
  const [nameControl, identifierControl] = identity();
  const accessCodeControl = accessCode();
  const accessCodeInput = accessCodeControl.querySelector("input");
  const updateRegistrationFields = () => {
    const isAdmin = roleSelect.value === "admin";
    const names = departments[roleSelect.value] || departments.student || [];
    const current = departmentSelect.value;
    departmentSelect.replaceChildren(el("option", "Choose a department"));
    departmentSelect.firstChild.value = "";
    for (const name of names) {
      const option = el("option", name);
      option.value = name;
      departmentSelect.append(option);
    }
    departmentSelect.value = names.includes(current) ? current : "";
    departmentControl.hidden = isAdmin;
    departmentSelect.disabled = isAdmin;
    departmentSelect.required = !isAdmin;
    identifierControl.firstChild.textContent = isAdmin
      ? "Administrator ID" : "Enrollment number or staff ID";
    accessCodeControl.hidden = !isAdmin;
    accessCodeInput.disabled = !isAdmin;
    accessCodeInput.required = isAdmin;
    if (!isAdmin) accessCodeInput.value = "";
  };
  roleSelect.addEventListener("change", updateRegistrationFields);
  updateRegistrationFields();
  const register = el("details");
  register.append(el("summary", "Create an account"), form("Register", [
    nameControl, identifierControl, roleControl, departmentControl, accessCodeControl, ...fields(),
  ], finish("register")));
  auth.append(panel(null, register));
  if (setup.available) {
    const initial = el("details");
    initial.append(el("summary", "Create the first administrator"),
      form("Create administrator", [
        ...identity(), accessCode(), ...fields(),
      ], finish("setup")));
    auth.append(panel(null, initial));
  }
  auth.append(link("Return to CampusFix", "/"));
  container.replaceChildren(auth);
}
