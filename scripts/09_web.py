"""Página web local para probar el asistente. Solo se ve desde esta computadora.

Normalmente se arranca con `bash scripts/iniciar.sh`.
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from asistente_rag.asistente import Asistente
from asistente_rag.conversacion import Conversacion

PAGINA = Path(__file__).resolve().parent.parent / "web" / "index.html"
LOGO = PAGINA.parent / "logo.png"
DIRECCION = ("127.0.0.1", 8000)
MAX_PREGUNTA = 300


class Manejador(BaseHTTPRequestHandler):
    asistente: Asistente
    charlas: dict[str, Conversacion] = {}  # una por pestaña del navegador
    turno = Lock()  # de a una pregunta: el modelo de embeddings corre en CPU

    def _enviar(self, codigo: int, tipo: str, cuerpo: bytes) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", f"{tipo}; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("X-Content-Type-Options", "nosniff")  # el navegador no adivina otro tipo de archivo
        self.send_header("X-Frame-Options", "SAMEORIGIN")  # ninguna otra página puede incrustar esta
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self) -> None:
        if self.path == "/logo.png":  # único archivo estático, con ruta fija (nada de rutas del usuario)
            return self._enviar(200, "image/png", LOGO.read_bytes())
        if self.path != "/":
            return self._enviar(404, "text/plain", b"No existe")
        self._enviar(200, "text/html", PAGINA.read_bytes())

    def do_POST(self) -> None:
        # Solo JSON desde esta misma página: otra web abierta en el navegador no puede usarlo.
        tipo = self.headers.get("Content-Type", "").split(";")[0]
        local = self.headers.get("Host", "") in {"127.0.0.1:8000", "localhost:8000"}
        if self.path != "/preguntar" or tipo != "application/json" or not local:
            return self._enviar(404, "text/plain", b"No existe")
        try:
            largo = min(int(self.headers.get("Content-Length", 0)), 4096)
            pedido = json.loads(self.rfile.read(largo))
            pregunta = pedido["pregunta"].strip()[:MAX_PREGUNTA]
            charla_id = str(pedido.get("charla", ""))[:40]
        except (ValueError, KeyError, TypeError, AttributeError):
            return self._enviar(400, "text/plain", b"Pedido invalido")
        if not pregunta:
            return self._enviar(400, "text/plain", b"Falta la pregunta")
        with self.turno:
            if len(self.charlas) > 200:  # no crecer sin límite
                self.charlas.clear()
            charla = self.charlas.setdefault(charla_id, Conversacion())
            respuesta = self.asistente.responder(pregunta, charla)
        self._enviar(200, "application/json", json.dumps(respuesta).encode())


def main() -> None:
    Manejador.asistente = Asistente()
    if "--modelo" in sys.argv:  # las preguntas abiertas las redacta el modelo local (necesita Ollama prendido)
        from asistente_rag.respuesta_modelo import RespondedorModelo
        Manejador.asistente.respondedor = RespondedorModelo(todos=Manejador.asistente.documentos)
        print("Modelo local activado para las preguntas abiertas.", flush=True)
    if "--agente" in sys.argv:  # el modelo elige herramientas (necesita Ollama prendido); si falla, contesta el código
        from asistente_rag.agente import Agente
        Manejador.asistente = Agente(Manejador.asistente)
        print("Agente con herramientas activado (qwen3:1.7b).", flush=True)
    print(f"Abrí http://{DIRECCION[0]}:{DIRECCION[1]}  (Ctrl+C para apagar)", flush=True)
    try:
        ThreadingHTTPServer(DIRECCION, Manejador).serve_forever()
    except KeyboardInterrupt:
        print("\nApagado.")


if __name__ == "__main__":
    main()
