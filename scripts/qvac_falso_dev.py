"""SOLO DESARROLLO: servidor falso compatible con OpenAI (POST /v1/chat/completions) para probar Atlas sin QVAC.

Primera llamada: devuelve una tool call según palabras de la pregunta. Segunda (hay mensaje `tool`): respuesta final.
Uso:  python scripts/qvac_falso_dev.py [puerto]   (por defecto 8129; escucha solo en 127.0.0.1)
Si FAKE_QVAC_DUMP apunta a un archivo, guarda ahí el último cuerpo recibido (para revisar qué le llega al modelo)."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

PASOS = [("lluvia", "alertas_lluvia", {}), ("costo", "costeo", {"id_zona": "ZD-01", "medida": "Muro de contención en ladera"}),
         ("plan", "plan_zona", {"id_zona": "ZD-01"}), ("inmueble", "explicar_inmueble", {"id_inmueble": "INM-00001"}),
         ("ranking", "ranking_zonas", {}), ("meta", "meta_reduccion", {}),
         ("malo", "herramienta_inexistente", {"x": "y"})]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):  # no registra nada
        pass

    def do_POST(self):
        cuerpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        if os.environ.get("FAKE_QVAC_DUMP"):
            open(os.environ["FAKE_QVAC_DUMP"], "w", encoding="utf-8").write(json.dumps(cuerpo, ensure_ascii=False))
        msgs = cuerpo["messages"]
        if self.headers.get("Authorization") != "Bearer clave-falsa-dev" or not self.path.endswith("/chat/completions"):
            self.send_response(401); self.end_headers(); return
        if msgs[-1]["role"] == "tool":
            msg = {"role": "assistant", "content": "Según la herramienta consultada: " + msgs[-1]["content"][:160]}
        else:
            q = msgs[-1]["content"].lower()
            nombre, args = next(((n, a) for k, n, a in PASOS if k in q), ("resumen_zona", {"id_zona": "ZD-01"}))
            msg = {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call_1", "type": "function", "function": {"name": nombre, "arguments": json.dumps(args)}}]}
        salida = json.dumps({"choices": [{"index": 0, "message": msg}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(salida))); self.end_headers(); self.wfile.write(salida)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8129), H).serve_forever()
