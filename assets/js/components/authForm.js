// Formulario reutilizable para registro e inicio de sesión.
function fieldTemplate({ name, label, type = "text", ...attributes }) {
  const extra = Object.entries(attributes)
    .map(([key, value]) => `${key}="${value}"`)
    .join(" ");

  return `
    <label for="${name}" class="solo-lector">${label}</label>
    <input id="${name}" name="${name}" type="${type}" placeholder="${label}" required ${extra}>
  `;
}

export function authForm({ title, fields, submitText, onSubmit, switchText, switchLink }) {
  const view = document.createElement("div");
  view.className = "caja";
  view.innerHTML = `
    <form class="tarjeta">
      <h1>${title}</h1>
      <div class="campos">${fields.map(fieldTemplate).join("")}</div>
      <p class="error" role="alert"></p>
      <button type="submit" class="boton">${submitText}</button>
    </form>
    <div class="cambiar">
      <span>${switchText}</span>
      <a class="boton" href="${switchLink.href}">${switchLink.text}</a>
    </div>
  `;

  const form = view.querySelector("form");
  const error = view.querySelector(".error");
  const button = form.querySelector("button");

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
