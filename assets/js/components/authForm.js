// Formulario reutilizable de inicio de sesión, construido con el DOM (sin innerHTML).
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  Object.assign(node, props);
  node.append(...children);
  return node;
}

function field({ name, label, type = "text", ...attributes }) {
  const input = el("input", { id: name, name, type, required: true });
  for (const [key, value] of Object.entries(attributes)) input.setAttribute(key, value);
  return el("div", { className: "campo" }, el("label", { htmlFor: name }, label), input);
}

export function authForm({ title, fields, submitText, onSubmit }) {
  const error = el("p", { className: "error" });
  error.setAttribute("role", "alert");
  const button = el("button", { type: "submit", className: "boton" }, submitText);
  const form = el(
    "form",
    { className: "tarjeta" },
    el("h1", {}, title),
    el("div", { className: "campos" }, ...fields.map(field)),
    error,
    button,
  );
  const view = el("div", { className: "caja" }, form);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.textContent = "";
    button.disabled = true;
    try {
      await onSubmit(Object.fromEntries(new FormData(form)));
      form.reset();
    } catch (problem) {
      error.textContent = problem.message;
    } finally {
      button.disabled = false;
    }
  });

  return view;
}
