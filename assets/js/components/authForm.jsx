// Formulario reutilizable de inicio de sesión (el enlace para cambiar de formulario es opcional).
import { useState } from "react";
import StarBorder from "./StarBorder.jsx";

export function AuthForm({ title, fields, draft, message = "", submitText, onSubmit, switchText, switchLink, starring }) {
  const [error, setError] = useState(message);
  const [sending, setSending] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setSending(true);
    try {
      await onSubmit(Object.fromEntries(new FormData(event.target)));
    } catch (problem) {
      setError(problem.message);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="caja deco">
      <div className="abanico" aria-hidden="true" />
      <form className="tarjeta" onSubmit={handleSubmit}>
        <h1>{title}</h1>
        <div className="campos">
          {fields.map(({ name, label, type = "text", ...attributes }) => (
            <div key={name}>
              <label htmlFor={name} className="etiqueta">{label}</label>
              <input
                id={name}
                name={name}
                type={type}
                placeholder={label}
                required
                defaultValue={draft[name]}
                onChange={(event) => (draft[name] = event.target.value)}
                {...attributes}
              />
            </div>
          ))}
        </div>
        <p className="error" role="alert">{error}</p>
        {starring ? (
          // Star Border (React Bits) con los colores del proyecto.
          <StarBorder
            className="boton"
            color="#fff8d6"
            backgroundColor="var(--vinotinto)"
            textColor="var(--amarillo-claro)"
            borderColor="var(--mostaza)"
            radius={2}
            thickness={2}
            duration={1.2}
            glow={1}
            sparkle
            hover="none"
          >
            {submitText}
          </StarBorder>
        ) : (
          <button type="submit" className="boton" disabled={sending}>{submitText}</button>
        )}
      </form>
      {switchLink && (
        <div className="cambiar">
          <span>{switchText}</span>
          <a className="boton" href={switchLink.href}>{switchLink.text}</a>
        </div>
      )}
    </div>
  );
}
