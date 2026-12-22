"""El recorrido completo de TikTok con un Chrome de verdad, contra una copia del formulario (`estudio_falso.html`)."""
import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from agenda import navegador, tiktok

try:
    navegador.ruta_chrome()
    HAY_CHROME = True
except navegador.SinNavegador:
    HAY_CHROME = False


class Sitio(BaseHTTPRequestHandler):
    usuario = "demo"
    recibido = []
    dias = 11
    nuevo = False  # TikTok enseña un formulario u otro según la cuenta

    def do_GET(self):
        if "account/info" in self.path:
            return self._dar(json.dumps({"data": {"username": self.usuario}}).encode(), "application/json")
        falso = Path(__file__).with_name("estudio_falso.html").read_bytes().replace(b"n < 11", b"n < %d" % self.dias)
        if self.nuevo:
            falso = falso.replace(b"NUEVO = false", b"NUEVO = true")
        self._dar(falso if "/upload" in self.path else b"<p>Posts</p>", "text/html; charset=utf-8")

    def do_POST(self):
        self.recibido.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self._dar(b"{}", "application/json")

    def _dar(self, cuerpo, tipo):
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *_):
        pass


@unittest.skipUnless(HAY_CHROME, "hace falta Google Chrome")
class Estudio(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(carpeta.cleanup)
        self.carpeta = Path(carpeta.name)
        self.video = self.carpeta / "v.mp4"
        self.video.write_bytes(b"video")
        Sitio.recibido = []
        web = ThreadingHTTPServer(("127.0.0.1", 0), Sitio)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        for p in (mock.patch.object(tiktok, "SITIO", f"http://127.0.0.1:{web.server_address[1]}"),
                  mock.patch.dict(os.environ, AGENDA_SIN_VENTANA="1")):
            p.start()
            self.addCleanup(p.stop)

    def programar(self, cuando, usuario="demo", ia=True):
        self.avisos = 0

        def antes():
            self.avisos += 1
        tiktok.programar(self.carpeta / "perfil", usuario, self.video, "Hola, ¿qué tal?\n\nSegundo párrafo 🧱\n#uno #dos",
                         cuando, ia, antes, self.carpeta / "captura.png")

    def test_llena_todo_y_programa_una_vez(self):
        cuando = (datetime.now().astimezone() + timedelta(days=9)).replace(hour=5, minute=5)  # «05» está en las dos columnas
        self.programar(cuando)
        self.assertEqual(len(Sitio.recibido), 1)
        r = Sitio.recibido[0]
        self.assertEqual((r["fecha"], r["hora"], r["ia"], r["trampa"]), (f"{cuando:%Y-%m-%d}", "05:05", True, None))
        self.assertIn("Segundo párrafo 🧱", r["texto"])
        self.assertNotIn("nombre-del-archivo", r["texto"])
        self.assertEqual(self.avisos, 1)

    def test_pasa_al_mes_siguiente(self):
        siguiente = (datetime.now().astimezone().replace(day=1, hour=19, minute=30) + timedelta(days=32)).replace(day=3)
        with mock.patch.object(Sitio, "dias", 60):
            self.programar(siguiente, ia=False)
        r = Sitio.recibido[0]
        self.assertEqual((r["fecha"], r["hora"], r["ia"]), (f"{siguiente:%Y-%m-%d}", "19:30", False))

    def test_con_otra_cuenta_o_sin_hora_posible_no_pulsa(self):
        with self.assertRaisesRegex(tiktok.HaceFaltaPersona, "@demo"):
            self.programar(datetime.now().astimezone() + timedelta(days=1), usuario="otra")
        with self.assertRaisesRegex(tiktok.NoSeProgramo, "día"):
            self.programar((datetime.now().astimezone() + timedelta(days=20)).replace(minute=0))
        self.assertEqual((Sitio.recibido, self.avisos), ([], 0))
        self.assertTrue((self.carpeta / "captura.png").exists())


class EstudioNuevo(Estudio):
    """Lo mismo, con el selector de fecha y hora que TikTok estrenó en diciembre de 2026."""

    def setUp(self):
        super().setUp()
        cambio = mock.patch.object(Sitio, "nuevo", True)
        cambio.start()
        self.addCleanup(cambio.stop)

    def test_lee_la_fecha_en_los_dos_idiomas(self):
        for texto in ("Dec 22, 2026", "22 dic 2026", "22 de diciembre de 2026"):
            self.assertEqual(tiktok._leer_fecha(texto), (2026, 12, 22))
        self.assertIsNone(tiktok._leer_fecha("mañana"))


if __name__ == "__main__":
    unittest.main()
