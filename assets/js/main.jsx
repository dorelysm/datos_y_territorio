// Punto de entrada: decide qué layout se muestra dentro de <app>.
import { useEffect, useLayoutEffect, useReducer, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Shell } from "./layouts/shell.jsx";
import { RegisterLayout } from "./layouts/register.jsx";
import { LoginLayout } from "./layouts/login.jsx";
import { HomeLayout } from "./layouts/home.jsx";
import { AdminLayout } from "./layouts/admin.jsx";
import { NotFoundLayout } from "./layouts/notFound.jsx";
import { Splash } from "./components/splash.jsx";
import { clearSession, getSession, saveSession } from "./services/storage.js";

const STAR_MS = 1200;
const publicRoutes = ["#/registro", "#/ingreso"];
// Cualquier otra dirección muestra el error 404.
const knownHashes = ["", "#", "#/", "#/inicio", ...publicRoutes];
const knownPaths = ["/", "/index.html"];
const isKnown = () => knownPaths.includes(location.pathname) && knownHashes.includes(location.hash);
const isAdmin = (user) => user?.rol === "admin";

const root = document.querySelector("app");

function App() {
  const [, refresh] = useReducer((n) => n + 1, 0);
  // La intro sale al abrir la página; en el error 404 se omite.
  const [loading, setLoading] = useState(isKnown);
  const [splash, setSplash] = useState(isKnown);
  const [starring, setStarring] = useState(false);
  const pendingAdmin = useRef(null);
  // Lo escrito en cada formulario, para no perderlo al pasar de uno a otro.
  const drafts = useRef({});

  useEffect(() => {
    window.addEventListener("hashchange", refresh);
    window.addEventListener("storage", refresh); // sesión abierta o cerrada en otra pestaña
    return () => {
      window.removeEventListener("hashchange", refresh);
      window.removeEventListener("storage", refresh);
    };
  }, []);

  const notFound = !isKnown();
  const session = getSession();
  let route = location.hash;
  if (session) route = "#/inicio";
  else if (!publicRoutes.includes(route)) route = "#/registro";

  useLayoutEffect(() => {
    document.body.classList.toggle("pagina-404", notFound);
    document.body.classList.toggle("pagina-admin", !notFound && isAdmin(session?.user));
    if (!notFound && location.hash !== route) history.replaceState(null, "", route);
    // Nada se puede tocar mientras dura la intro o el destello del botón.
    root.inert = loading || starring;
  });

  function enter(user) {
    saveSession(user);
    drafts.current = {};
    setStarring(false);
    location.hash = "#/inicio";
    refresh();
  }

  function startSession(user) {
    if (!isAdmin(user)) return enter(user);
    // Solo el administrador ve el destello en el botón y la pantalla de carga.
    pendingAdmin.current = user;
    setStarring(true);
    setTimeout(() => setSplash(true), STAR_MS);
  }

  function endSession() {
    clearSession();
    location.hash = "#/ingreso";
  }

  function finishSplash() {
    setLoading(false);
    if (pendingAdmin.current) {
      enter(pendingAdmin.current);
      pendingAdmin.current = null;
    }
  }

  let view;
  if (notFound) view = <NotFoundLayout />;
  else if (isAdmin(session?.user)) view = <AdminLayout onLogout={endSession} />;
  else if (session) view = <HomeLayout session={session} onLogout={endSession} />;
  else if (route === "#/ingreso") {
    view = <LoginLayout key={route} draft={(drafts.current[route] ??= {})} starring={starring} onSuccess={startSession} />;
  } else {
    view = <RegisterLayout key={route} draft={(drafts.current[route] ??= {})} onSuccess={startSession} />;
  }

  return (
    <>
      <Shell>{loading ? null : view}</Shell>
      {splash && <Splash onFinish={finishSplash} onExit={() => setSplash(false)} />}
    </>
  );
}

createRoot(root).render(<App />);
