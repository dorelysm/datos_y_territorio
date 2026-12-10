"""Pantalla de gestión de usuarios del administrador: comprobaciones sobre el texto fuente."""
from __future__ import annotations

import re
from pathlib import Path

JS = Path(__file__).resolve().parents[2] / "assets" / "js"
COMPONENTE = JS / "components" / "gestionUsuarios.jsx"


def test_componente_y_helpers_existen():
    assert COMPONENTE.is_file()
    api = (JS / "services" / "api.js").read_text(encoding="utf-8")
    for nombre in ("listarUsuarios", "crearUsuario", "modificarUsuario"):
        assert f"export const {nombre}" in api


def test_admin_solo_muestra_usuarios_al_administrador():
    admin = (JS / "layouts" / "admin.jsx").read_text(encoding="utf-8")
    assert "<GestionUsuarios" in admin
    assert 'const esAdmin = user.rol === "administrador"' in admin
    # Las vistas Usuarios y Alertas solo existen en la lista del administrador.
    assert re.search(r'esAdmin\s*\?\s*\[[^\]]*"usuarios"[^\]]*"alertas"', admin, re.S)
    # El analista solo tiene Mapa, Prioridad y Plan (sin Usuarios ni Alertas).
    assert re.search(r':\s*\[\{ id: "mapa", nombre: "Mapa" \}, \{ id: "prioridad"[^\]]*"plan"[^\]]*\}\];', admin)


def test_roles_incluyen_ciudadano():
    src = COMPONENTE.read_text(encoding="utf-8")
    for rol in ("administrador", "analista", "tecnico", "ciudadano"):
        assert f'valor: "{rol}"' in src
    assert "Ciudadano (persona natural)" in src


def test_sin_innerhtml():
    assert "innerHTML" not in COMPONENTE.read_text(encoding="utf-8")
