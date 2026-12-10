// Punto de entrada: decide qué layout se muestra dentro de <app>.
// El estado de sesión sale de GET /api/auth/yo (cookie HttpOnly), nunca del navegador.
import { useEffect, useLayoutEffect, useReducer, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Shell } from "./layouts/shell.jsx";
import { LoginLayout } from "./layouts/login.jsx";
import { HomeLayout } from "./layouts/home.jsx";
import { AdminLayout } from "./layouts/admin.jsx";
import { CiudadanoLayout } from "./layouts/ciudadano.jsx";
import { NotFoundLayout } from "./layouts/notFound.jsx";
import { Splash } from "./components/splash.jsx";
import { logout, yo } from "./services/api.js";
import { marcarSesion } from "./alerta/regano/contador.js";

const STAR_MS = 1200;
// Cualquier otra dirección muestra el error 404 (se ignora la parte de consulta ?a=b).
const knownHashes = ["", "#", "#/", "#/inicio", "#/ingreso", "#/ciudadano"];
const knownPaths = ["/", "/index.html"];
const isKnown = () => knownPaths.includes(location.pathname) && knownHashes.includes(location.hash.split("?")[0]);
const isCitizen = () => location.hash.split("?")[0] === "#/ciudadano";
const isAdmin = (user) => user?.rol === "administrador";
// Analista y administrador ven el panel con el mapa; el técnico conserva la pantalla de inicio.
const isCiudadano = (user) => user?.rol === "ciudadano";
const usesPanel = (user) => user?.rol === "administrador" || user?.rol === "analista";
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const root = document.querySelector("app");

function App() {
  const [, refresh] = useReducer((n) => n + 1, 0);
  // La intro sale al abrir la página (no con "reducir movimiento"); en el error 404 se omite.
  const [loading, setLoading] = useState(() => isKnown() && !reducedMotion());
  const [splash, setSplash] = useState(() => isKnown() && !reducedMotion());
  const [starring, setStarring] = useState(false);
  // undefined = aún no se sabe si hay sesión; null = sin sesión.
  const [user, setUser] = useState(undefined);
  const [notice, setNotice] = useState("");
  const pendingAdmin = useRef(null);
  const previousView = useRef(null);
  // Lo escrito en el formulario, para no perderlo al re-renderizar.
  const drafts = useRef({});

  // Con sesión iniciada, el contador de consultas anónimas vuelve a 0.
  useEffect(() => marcarSesion(Boolean(user)), [user]);

  useEffect(() => {
    let cancelled = false;
    yo().then((u) => !cancelled && setUser(u), () => !cancelled && setUser(null));
    const expired = () => {
      setUser((current) => {
        if (current) setNotice("Tu sesión terminó, vuelve a ingresar.");
        return null;
      });
    };
    window.addEventListener("hashchange", refresh);
    window.addEventListener("sesion-expirada", expired);
    return () => {
      cancelled = true;
      window.removeEventListener("hashchange", refresh);
      window.removeEventListener("sesion-expirada", expired);
    };
  }, []);

  const notFound = !isKnown();
  // La vista ciudadana es pública: se muestra con o sin sesión y no depende de /api/auth/yo.
  // Quien entra con rol ciudadano siempre ve la vista ciudadana, sea cual sea la dirección.
  const citizen = !notFound && (isCitizen() || isCiudadano(user));
  const checking = user === undefined && !citizen;
  const route = user ? "#/inicio" : "#/ingreso";
  const viewName = notFound ? "404" : citizen ? "ciudadano" : user ? (usesPanel(user) ? "admin" : "inicio") : "ingreso";

  useLayoutEffect(() => {
    document.body.classList.toggle("pagina-404", notFound);
    document.body.classList.toggle("pagina-ciudadana", citizen);
    document.body.classList.toggle("pagina-admin", !notFound && !citizen && usesPanel(user));
    if (!notFound && !checking) {
      const target = isCiudadano(user) ? "#/ciudadano" : citizen ? null : route;
      if (target && location.hash !== target) history.replaceState(null, "", target);
    }
    // Nada se puede tocar mientras dura la intro o el destello del botón.
    root.inert = loading || starring;
  });

  // Al cambiar de vista (iniciar o cerrar sesión) el foco pasa al título de la vista nueva.
  useEffect(() => {
    if (loading || checking) return;
    if (previousView.current !== null && previousView.current !== viewName) {
      const h1 = root.querySelector("h1");
      if (h1) {
        h1.tabIndex = -1;
        h1.focus({ preventScroll: true });
      }
    }
    previousView.current = viewName;
  });

  function enter(next) {
    drafts.current = {};
    setNotice("");
    setStarring(false);
    setUser(next);
    location.hash = isCiudadano(next) ? "#/ciudadano" : "#/inicio";
  }

  function startSession(next) {
    if (!isAdmin(next) || reducedMotion()) return enter(next);
    // Solo el administrador ve el destello en el botón y la pantalla de carga.
    pendingAdmin.current = next;
    setStarring(true);
    setTimeout(() => setSplash(true), STAR_MS);
  }

  async function endSession() {
    try {
      await logout();
    } catch {
      // aunque falle la llamada, se vuelve al ingreso
    }
    drafts.current = {};
    setUser(null);
    location.hash = "#/ingreso";
  }

  function finishSplash() {
    setLoading(false);
    if (pendingAdmin.current) {
      enter(pendingAdmin.current);
      pendingAdmin.current = null;
    }
  }

  let view = null;
  if (notFound) view = <NotFoundLayout />;
  else if (citizen) view = <CiudadanoLayout user={isCiudadano(user) ? user : null} onLogout={endSession} onUserChange={setUser} />;
  else if (checking) view = null;
  else if (usesPanel(user)) view = <AdminLayout user={user} onLogout={endSession} onUserChange={setUser} />;
  else if (user) view = <HomeLayout user={user} onUserChange={setUser} onLogout={endSession} />;
  else {
    view = (
      <LoginLayout
        key={notice}
        draft={(drafts.current[route] ??= {})}
        message={notice}
        starring={starring}
        onSuccess={startSession}
      />
    );
  }

  return (
    <>
      <Shell>{loading ? null : view}</Shell>
      {splash && <Splash onFinish={finishSplash} onExit={() => setSplash(false)} />}
    </>
  );
}

createRoot(root).render(<App />);
