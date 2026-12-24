"""El servidor del panel. Solo escucha en 127.0.0.1: nadie más en tu red puede abrirlo.

Aun así, una página cualquiera abierta en tu navegador podría intentar llamarlo. Por eso cada petición
comprueba `Host`, y las que cambian algo exigen además la cabecera `X-Agenda`, que otra web no puede
enviar sin un permiso CORS que aquí nunca se da.
"""
import json
import mimetypes
import re
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .conexiones import paginas_de_meta
from .modelo import Invalido

WEB = Path(__file__).parent / "web"
TOPE_JSON = 200_000
CSP = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"

mimetypes.add_type("text/javascript", ".js")  # en Windows el registro a veces dice otra cosa


def crear(agenda, puerto):
    clase = type("Peticion", (Peticion,), {"agenda": agenda, "puerto": puerto})
    return ThreadingHTTPServer(("127.0.0.1", puerto), clase)


class Peticion(BaseHTTPRequestHandler):
    agenda = None
    puerto = 0
    protocol_version = "HTTP/1.1"

    # (método, ruta, acción). La acción recibe la petición, los grupos de la ruta y el JSON del cuerpo.
    RUTAS = [
        ("GET", r"/api/resumen", lambda s, _: s.agenda.resumen()),
        ("POST", r"/api/cuentas", lambda s, d: s.agenda.guardar_cuenta(d)),
        ("PUT", r"/api/cuentas/([\w-]+)", lambda s, d, c: s.agenda.guardar_cuenta(d, c)),
        ("DELETE", r"/api/cuentas/([\w-]+)", lambda s, _, c: s.agenda.borrar_cuenta(c)),
        ("POST", r"/api/cuentas/([\w-]+)/comprobar", lambda s, _, c: s.agenda.comprobar(c)),
        ("POST", r"/api/cuentas/([\w-]+)/meta",
         lambda s, d, c: s.agenda.conectar_meta(c, d["token"].strip(), d["pagina"])),
        ("POST", r"/api/cuentas/([\w-]+)/tiktok",
         lambda s, d, c: s.agenda.conectar_tiktok(c, d["usuario"].strip().lstrip("@"))),
        ("POST", r"/api/cuentas/([\w-]+)/youtube",
         lambda s, _, c: {"enlace": s.agenda.enlace_google(c, s.regreso())}),
        ("DELETE", r"/api/cuentas/([\w-]+)/(instagram|facebook|youtube|tiktok)",
         lambda s, _, c, red: s.agenda.desconectar(c, red)),
        ("POST", r"/api/meta/paginas", lambda s, d: paginas_de_meta(d["token"].strip())),
        ("POST", r"/api/google/app",
         lambda s, d: s.agenda.guardar_app_google(d["client_id"].strip(), d["client_secret"].strip())),
        ("POST", r"/api/publicaciones", lambda s, d: s.agenda.guardar(d)),
        ("PUT", r"/api/publicaciones/([\w-]+)", lambda s, d, p: s.agenda.guardar(d, p)),
        ("DELETE", r"/api/publicaciones/([\w-]+)", lambda s, _, p: s.agenda.borrar(p)),
        ("POST", r"/api/publicaciones/([\w-]+)/agendar", lambda s, _, p: s.agenda.agendar(p)),
        ("POST", r"/api/publicaciones/([\w-]+)/cancelar", lambda s, _, p: s.agenda.cancelar(p)),
        ("POST", r"/api/publicaciones/([\w-]+)/(\w+)/(publicada|reintentar)",
         lambda s, _, p, red, accion: s.agenda.resolver(p, red, accion)),
    ]

    def do_GET(self): self._atender("GET")
    def do_POST(self): self._atender("POST")
    def do_PUT(self): self._atender("PUT")
    def do_DELETE(self): self._atender("DELETE")

    def _atender(self, metodo):
        ruta, _, consulta = self.path.partition("?")
        try:
            if self.headers.get("Host") not in (f"127.0.0.1:{self.puerto}", f"localhost:{self.puerto}"):
                return self._json(403, {"error": "Origen no permitido"})
            if metodo != "GET" and self.headers.get("X-Agenda") != "1":
                return self._json(403, {"error": "Origen no permitido"})
            if metodo == "POST" and ruta == "/api/videos":
                return self._recibir(self.agenda.almacen.recibir_video)
            if metodo == "POST" and ruta == "/api/imagenes":
                return self._recibir(self.agenda.almacen.recibir_imagen)
            for m, patron, accion in self.RUTAS:
                encaja = re.fullmatch(patron, ruta)
                if m == metodo and encaja:
                    resultado = accion(self, self._cuerpo(), *encaja.groups())
                    return self._json(200, resultado if resultado is not None else {"bien": True})
            if metodo == "GET" and ruta == "/oauth/google":
                return self._volver_de_google(dict(urllib.parse.parse_qsl(consulta)))
            if metodo == "GET" and ruta.startswith("/videos/"):
                return self._archivo(ruta.removeprefix("/videos/"), "video/mp4")
            if metodo == "GET" and ruta.startswith("/imagenes/"):
                return self._archivo(ruta.removeprefix("/imagenes/"), "image/jpeg")
            if metodo == "GET":
                return self._pagina(ruta)
            self._json(404, {"error": "No existe"})
        except Invalido as e:
            self._json(400, {"error": str(e)})
        except (KeyError, AttributeError, TypeError, ValueError):
            self._json(400, {"error": "Faltan datos o vienen mal escritos"})
        except (ConnectionError, TimeoutError):
            self.close_connection = True  # el navegador se fue; con el video es normal
        except Exception as e:  # sin detalles: el mensaje de una librería podría traer una credencial
            self._json(500, {"error": f"Algo falló ({type(e).__name__}). Vuelve a intentarlo"})

    def regreso(self):
        return f"http://127.0.0.1:{self.puerto}/oauth/google"

    # ── Entradas ──
    def _cuerpo(self):
        total = int(self.headers.get("Content-Length") or 0)
        if total > TOPE_JSON:
            self.close_connection = True
            raise Invalido("Demasiados datos")
        datos = json.loads(self.rfile.read(total)) if total else {}
        if not isinstance(datos, dict):
            raise ValueError
        return datos

    def _recibir(self, guardar):
        self.close_connection = True  # si se rechaza a medias, lo que falte del cuerpo no se confunde con otra petición
        self._json(200, guardar(self.rfile, int(self.headers.get("Content-Length") or 0)))

    def _volver_de_google(self, datos):
        try:
            self.agenda.terminar_google(datos.get("state"), datos.get("code"), self.regreso())
            aviso = "conectado=youtube"
        except Invalido as e:
            aviso = "error=" + urllib.parse.quote(str(e))
        self.send_response(302)
        self.send_header("Location", f"/#cuentas?{aviso}")
        self.send_header("Content-Length", "0")
        self.end_headers()

    # ── Salidas ──
    def _json(self, codigo, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode()
        self._cabeceras(codigo, "application/json; charset=utf-8", len(cuerpo))
        self.wfile.write(cuerpo)

    def _cabeceras(self, codigo, tipo, largo, **extra):
        self.send_response(codigo)
        for nombre, valor in {"Content-Type": tipo, "Content-Length": largo, "Cache-Control": "no-store",
                              "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                              "Content-Security-Policy": CSP, **extra}.items():
            self.send_header(nombre, str(valor))
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()

    def _pagina(self, ruta):
        archivo = (WEB / (ruta.lstrip("/") or "index.html")).resolve()
        if WEB.resolve() not in archivo.parents or not archivo.is_file():
            return self._json(404, {"error": "No existe"})
        contenido = archivo.read_bytes()
        tipo = mimetypes.guess_type(archivo.name)[0] or "application/octet-stream"
        self._cabeceras(200, f"{tipo}; charset=utf-8" if tipo.startswith("text/") else tipo, len(contenido))
        self.wfile.write(contenido)

    def _archivo(self, nombre, tipo):
        """Lo sirve por tramos, que es lo que pide el reproductor para poder adelantar."""
        ruta = self.agenda.almacen.ruta(nombre)
        if not ruta.is_file():
            return self._json(404, {"error": "No existe"})
        total = ruta.stat().st_size
        rango = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        inicio = int(rango[1]) if rango else 0
        fin = min(int(rango[2]), total - 1) if rango and rango[2] else total - 1
        if inicio > fin:
            return self._cabeceras(416, tipo, 0, **{"Content-Range": f"bytes */{total}"})
        extra = {"Accept-Ranges": "bytes"}
        if rango:
            extra["Content-Range"] = f"bytes {inicio}-{fin}/{total}"
        self._cabeceras(206 if rango else 200, tipo, fin - inicio + 1, **extra)
        with ruta.open("rb") as f:
            f.seek(inicio)
            faltan = fin - inicio + 1
            while faltan:
                trozo = f.read(min(faltan, 256 * 1024))
                if not trozo:
                    break
                self.wfile.write(trozo)
                faltan -= len(trozo)

    def log_message(self, *_):
        """Sin registro: la vuelta de Google trae un código en la dirección."""
