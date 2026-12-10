// Gestión de usuarios para administradores: alta, cambio de rol, activar/desactivar y restablecer clave.
import { useCallback, useEffect, useState } from "react";
import { listarUsuarios, crearUsuario, modificarUsuario } from "../services/api.js";

export const ROLES_USUARIO = [
  { valor: "administrador", etiqueta: "Administrador" },
  { valor: "analista", etiqueta: "Analista" },
  { valor: "tecnico", etiqueta: "Técnico de campo" },
  { valor: "ciudadano", etiqueta: "Ciudadano (persona natural)" },
];
const ETIQUETA = Object.fromEntries(ROLES_USUARIO.map((r) => [r.valor, r.etiqueta]));
const MIN_CLAVE = 12;

function Mensajes({ error, ok }) {
  return (
    <>
      {error && <p role="alert" className="usuarios-error">{error}</p>}
      {ok && <p role="status" className="usuarios-ok">{ok}</p>}
    </>
  );
}

function FormularioAlta({ onCreado }) {
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");
  const [sending, setSending] = useState(false);

  async function enviar(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const f = new FormData(form);
    const password = String(f.get("password") ?? "");
    setError("");
    setOk("");
    if (password.length < MIN_CLAVE) return setError(`La clave debe tener al menos ${MIN_CLAVE} caracteres.`);
    if (password !== String(f.get("password2") ?? "")) return setError("Las claves no coinciden.");
    setSending(true);
    try {
      const username = String(f.get("username") ?? "").trim();
      await crearUsuario({ username, password, rol: String(f.get("rol")) });
      form.reset();
      setOk(`Usuario ${username} creado.`);
      onCreado();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setSending(false);
    }
  }

  return (
    <form className="usuarios-alta" onSubmit={enviar}>
      <h2>Nuevo usuario</h2>
      <label htmlFor="usr-username">Usuario</label>
      <input id="usr-username" name="username" required minLength={3} maxLength={60}
        pattern="[A-Za-z0-9._\-]+" autoComplete="off" />
      <label htmlFor="usr-password">Clave</label>
      <input id="usr-password" name="password" type="password" required minLength={MIN_CLAVE} autoComplete="new-password" />
      <label htmlFor="usr-password2">Repetir clave</label>
      <input id="usr-password2" name="password2" type="password" required minLength={MIN_CLAVE} autoComplete="new-password" />
      <label htmlFor="usr-rol">Rol</label>
      <select id="usr-rol" name="rol" defaultValue="analista">
        {ROLES_USUARIO.map((r) => <option key={r.valor} value={r.valor}>{r.etiqueta}</option>)}
      </select>
      <button type="submit" className="boton" disabled={sending}>Crear usuario</button>
      <p className="usuarios-nota">Los usuarios nuevos deben aceptar el aviso de privacidad en su primer inicio de sesión.</p>
      <Mensajes error={error} ok={ok} />
    </form>
  );
}

function Fila({ u, ocupado, onCambio }) {
  const [rol, setRol] = useState(u.rol);
  const [clave, setClave] = useState(null); // null = formulario cerrado

  return (
    <tr>
      <th scope="row">{u.username}</th>
      <td>
        <label className="usuarios-oculto" htmlFor={`rol-${u.id}`}>Rol de {u.username}</label>
        <select id={`rol-${u.id}`} value={rol} onChange={(e) => setRol(e.target.value)} disabled={ocupado}>
          {ROLES_USUARIO.map((r) => <option key={r.valor} value={r.valor}>{r.etiqueta}</option>)}
        </select>
      </td>
      <td>{u.activo ? "Activo" : "Inactivo"}</td>
      <td>{u.aviso_aceptado_en ? "Sí" : "No"}</td>
      <td className="usuarios-acciones">
        <button type="button" className="boton" disabled={ocupado || rol === u.rol}
          onClick={() => onCambio(u, { rol }, `Rol de ${u.username} actualizado a ${ETIQUETA[rol]}.`)}>
          Guardar rol
        </button>
        <button type="button" className="boton" disabled={ocupado}
          onClick={() => onCambio(u, { activo: !u.activo }, `Usuario ${u.username} ${u.activo ? "desactivado" : "activado"}.`)}>
          {u.activo ? "Desactivar" : "Activar"}
        </button>
        {clave === null ? (
          <button type="button" className="boton" disabled={ocupado} onClick={() => setClave("")}>Restablecer clave</button>
        ) : (
          <form className="usuarios-clave" onSubmit={async (e) => {
            e.preventDefault();
            if (clave.length < MIN_CLAVE) return onCambio(u, null, "", `La clave debe tener al menos ${MIN_CLAVE} caracteres.`);
            if (await onCambio(u, { password: clave }, `Clave de ${u.username} restablecida.`)) setClave(null);
          }}>
            <label className="usuarios-oculto" htmlFor={`clave-${u.id}`}>Nueva clave de {u.username}</label>
            <input id={`clave-${u.id}`} type="password" value={clave} minLength={MIN_CLAVE} required
              autoComplete="new-password" placeholder="Nueva clave" onChange={(e) => setClave(e.target.value)} />
            <button type="submit" className="boton" disabled={ocupado}>Aplicar</button>
            <button type="button" className="boton" onClick={() => setClave(null)}>Cancelar</button>
          </form>
        )}
      </td>
    </tr>
  );
}

export function GestionUsuarios() {
  const [usuarios, setUsuarios] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");

  const cargar = useCallback(async (signal) => {
    try {
      setUsuarios(await listarUsuarios(signal));
    } catch (problem) {
      if (problem.name !== "AbortError") setError(problem.message);
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => {
    const control = new AbortController();
    cargar(control.signal);
    return () => control.abort();
  }, [cargar]);

  // Devuelve true si el cambio se aplicó.
  async function cambiar(u, cambios, exito, errorLocal) {
    setError(errorLocal ?? "");
    setOk("");
    if (!cambios) return false;
    setOcupado(true);
    try {
      await modificarUsuario(u.id, cambios);
      setOk(exito);
      await cargar();
      return true;
    } catch (problem) {
      setError(problem.message);
      return false;
    } finally {
      setOcupado(false);
    }
  }

  return (
    <div className="usuarios">
      <FormularioAlta onCreado={() => cargar()} />
      <section className="usuarios-lista" aria-label="Usuarios registrados">
        <h2>Usuarios</h2>
        <Mensajes error={error} ok={ok} />
        {cargando ? <p>Cargando…</p> : (
          <div className="usuarios-scroll" tabIndex={0} role="region" aria-label="Tabla de usuarios">
            <table>
              <caption className="usuarios-oculto">Usuarios, roles y estado</caption>
              <thead>
                <tr>
                  <th scope="col">Usuario</th>
                  <th scope="col">Rol</th>
                  <th scope="col">Estado</th>
                  <th scope="col">Aviso aceptado</th>
                  <th scope="col">Acciones</th>
                </tr>
              </thead>
              <tbody>
                {usuarios.map((u) => <Fila key={`${u.id}-${u.rol}`} u={u} ocupado={ocupado} onCambio={cambiar} />)}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
