"""El panel: reglas de las publicaciones, agendar y cancelar, y la puerta del servidor local."""
import http.client
import io
import json
import tempfile
import threading
import unittest
from datetime import timedelta
from unittest import mock

from agenda import conexiones, modelo, servidor, tiktok
from agenda.agenda import Agenda
from agenda.almacen import Almacen
from agenda.modelo import Invalido
from agenda.reparto import Reparto

MP4 = b"\0\0\0\x18ftypmp42" + b"\0" * 50


def en(minutos):
    return modelo.a_texto(modelo.ahora() + timedelta(minutes=minutos))


class NubeFalsa:
    def __init__(self):
        self.avisos, self.estado, self.credenciales, self.videos = {}, {}, {}, set()

    def subir_video(self, ident, ruta): self.videos.add(ident)
    def guardar_publicacion(self, p): self.ultima = json.loads(json.dumps(p))
    def programar(self, p, red): self.avisos[f"{p['id']}-{red}"] = p["redes"][red]["cuando"]
    def cancelar(self, ident, red): self.avisos.pop(f"{ident}-{red}", None)
    def borrar_publicacion(self, p): self.videos.discard(p["id"])
    def estados(self): return self.estado
    def poner_estado(self, ident, red, e): self.estado.setdefault(ident, {})[red] = e
    def borrar_estado(self, ident, red): del self.estado[ident][red]
    def guardar_credencial(self, nombre, valor): self.credenciales[nombre] = valor
    def borrar_credencial(self, nombre): self.credenciales.pop(nombre, None)


class Base(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.nube = NubeFalsa()
        self.agenda = Agenda(Almacen(carpeta.name), self.nube)
        self.agenda.guardar_cuenta({"nombre": "Mi Marca"})
        cuenta = self.agenda.almacen.cuentas()["mi-marca"]
        cuenta["redes"] = {r: {"usuario": "x", "unico": r} for r in ("instagram", "youtube", "tiktok")}
        self.agenda.almacen.guardar_cuenta(cuenta)
        self.video = self.agenda.almacen.recibir_video(io.BytesIO(MP4), len(MP4))

    def datos(self, **cambios):
        return {"cuenta": "mi-marca", "titulo": "Hola", "texto": "Texto", "video": self.video,
                "redes": {"instagram": {"cuando": en(60)}, "youtube": {"cuando": en(120)}}, **cambios}


class Publicaciones(Base):
    def test_cada_red_tiene_su_hora(self):
        p = self.agenda.guardar(self.datos())
        self.agenda.agendar(p["id"])
        self.assertEqual(len(set(self.nube.avisos.values())), 2)

    def test_guardar_no_programa_nada(self):
        self.agenda.guardar(self.datos())
        self.assertEqual(self.nube.avisos, {})

    def test_sin_aws_no_se_puede_agendar(self):
        self.agenda.nube = None
        p = self.agenda.guardar(self.datos())
        with self.assertRaisesRegex(Invalido, "conecta AWS"):
            self.agenda.agendar(p["id"])

    def test_no_agenda_en_el_pasado(self):
        p = self.agenda.guardar(self.datos(redes={"instagram": {"cuando": en(-5)}}))
        with self.assertRaisesRegex(Invalido, "ya pasó"):
            self.agenda.agendar(p["id"])

    def test_no_agenda_una_red_sin_conectar(self):
        p = self.agenda.guardar(self.datos(redes={"facebook": {"cuando": en(60)}}))
        with self.assertRaisesRegex(Invalido, "no está conectado"):
            self.agenda.agendar(p["id"])

    def test_editar_cancela_los_avisos_viejos(self):
        p = self.agenda.guardar(self.datos())
        self.agenda.agendar(p["id"])
        self.agenda.guardar(self.datos(redes={"instagram": {"cuando": en(90)}}), p["id"])
        self.assertEqual(self.nube.avisos, {})

    def test_lo_ya_publicado_no_se_vuelve_a_agendar(self):
        p = self.agenda.guardar(self.datos())
        self.agenda.agendar(p["id"])
        self.nube.avisos.clear()
        self.nube.poner_estado(p["id"], "instagram", {"estado": "publicada", "momento": 0})
        self.agenda.guardar(self.datos(titulo="Otro"), p["id"])
        self.agenda.agendar(p["id"])
        self.assertEqual(list(self.nube.avisos), [f"{p['id']}-youtube"])
        with self.assertRaisesRegex(Invalido, "ni de video"):
            otro = self.agenda.almacen.recibir_video(io.BytesIO(MP4), len(MP4))
            self.agenda.guardar(self.datos(video=otro), p["id"])

    def test_reintentar_solo_lo_que_fallo(self):
        p = self.agenda.guardar(self.datos())
        self.agenda.agendar(p["id"])
        with self.assertRaises(Invalido):
            self.agenda.resolver(p["id"], "instagram", "reintentar")
        self.nube.poner_estado(p["id"], "instagram", {"estado": "error", "error": "x", "momento": 0})
        self.agenda.resolver(p["id"], "instagram", "reintentar")
        aviso = self.nube.avisos[f"{p['id']}-instagram"]
        self.assertEqual(aviso, self.nube.ultima["redes"]["instagram"]["cuando"])  # si no, la función lo ignoraría
        self.assertNotIn("instagram", self.nube.estado[p["id"]])

    def test_lo_cortado_a_medias_se_marca_para_revisar(self):
        p = self.agenda.guardar(self.datos())
        self.nube.poner_estado(p["id"], "instagram", {"estado": "publicando", "momento": 0})
        visto = self.agenda.resumen()["publicaciones"][0]["redes"]["instagram"]["estado"]
        self.assertEqual(visto["estado"], "dudosa")

    def test_borrar_quita_avisos_y_video(self):
        p = self.agenda.guardar(self.datos())
        self.agenda.agendar(p["id"])
        self.agenda.borrar(p["id"])
        self.assertEqual((self.nube.avisos, self.nube.videos), ({}, set()))
        self.assertFalse(self.agenda.almacen.ruta_video(self.video["archivo"]).exists())

    def test_limites_de_texto(self):
        with self.assertRaisesRegex(Invalido, "Instagram"):
            self.agenda.guardar(self.datos(texto="a" * 2201))
        self.assertEqual(modelo.largo("🧱"), 2)

    def test_solo_acepta_mp4(self):
        with self.assertRaisesRegex(Invalido, "MP4"):
            self.agenda.almacen.recibir_video(io.BytesIO(b"<html>" * 9), 54)


class TikTok(Base):
    def setUp(self):
        super().setUp()
        self.subidas = []
        self.falla = []

        def programar(perfil, usuario, video, texto, cuando, ia, antes, captura):
            if self.falla:
                raise self.falla.pop(0)
            antes()
            self.subidas.append((usuario, texto, cuando, ia))
        for p in (mock.patch.object(tiktok, "programar", programar),
                  mock.patch("agenda.reparto.CERROJO", 0)):  # un panel abierto no debe frenar las pruebas
            p.start()
            self.addCleanup(p.stop)
        self.reparto = Reparto(self.agenda)

    def agendada(self, minutos=60):
        p = self.agenda.guardar(self.datos(redes={"tiktok": {"cuando": en(minutos)}}))
        self.agenda.agendar(p["id"])
        return p["id"]

    def estado(self):
        return self.agenda.resumen()["publicaciones"][0]["redes"]["tiktok"]["estado"]["estado"]

    def test_funciona_sin_aws(self):
        self.agenda.nube = None
        self.agendada()
        self.assertEqual(self.reparto.pasada(), 1)
        self.assertEqual(self.estado(), "en_red")

    def test_la_etiqueta_de_ia_se_decide_aparte(self):
        for datos in ({"ia": True}, {"ia": True, "ia_tiktok": False}):
            p = self.agenda.guardar({**self.datos(redes={"tiktok": {"cuando": en(60)}}), **datos})
            self.agenda.agendar(p["id"])
            self.reparto.pasada()
        self.assertEqual([s[3] for s in self.subidas], [True, False])

    def test_no_se_sube_dos_veces(self):
        self.agendada()
        self.reparto.pasada()
        self.reparto.pasada()
        self.assertEqual(len(self.subidas), 1)

    def test_espera_a_que_falten_diez_dias(self):
        self.agendada(60 * 24 * 12)
        self.assertEqual((self.reparto.pasada(), self.estado()), (0, "programada"))

    def test_la_hora_queda_en_multiplos_de_cinco(self):
        self.agendada(63)
        self.reparto.pasada()
        self.assertEqual(self.subidas[0][2].minute % 5, 0)

    def test_un_fallo_seguro_se_repite_y_uno_dudoso_no(self):
        self.falla = [tiktok.NoSeProgramo("x")]
        self.agendada()
        self.assertEqual(self.reparto.pasada(), 1)
        self.falla = [tiktok.Dudoso("x")]
        ident = self.agendada()
        self.assertEqual(self.reparto.pasada(), 0)
        self.assertEqual(self.agenda.almacen.estados_tiktok()[ident]["estado"], "dudosa")

    def test_sin_sesion_no_insiste(self):
        self.falla = [tiktok.HaceFaltaPersona("x")] * 2
        ident = self.agendada()
        self.reparto.pasada()
        self.assertEqual((self.estado(), len(self.falla)), ("error", 1))
        self.falla.clear()
        self.agenda.resolver(ident, "tiktok", "reintentar")
        self.assertEqual(self.reparto.pasada(), 1)

    def test_cancelar_antes_de_entregarla(self):
        ident = self.agendada()
        self.agenda.cancelar(ident)
        self.assertEqual(self.reparto.pasada(), 0)

    def test_tiktok_no_viaja_a_aws(self):
        p = self.agenda.guardar(self.datos(redes={"instagram": {"cuando": en(60)}, "tiktok": {"cuando": en(60)}}))
        self.agenda.agendar(p["id"])
        self.assertEqual(list(self.nube.avisos), [f"{p['id']}-instagram"])


class Cuentas(Base):
    def test_la_credencial_va_a_la_nube_y_no_al_disco(self):
        paginas = [{"id": "9", "nombre": "Pagina", "instagram": "marca"}]
        with mock.patch.object(conexiones, "paginas_de_meta", return_value=paginas):
            self.agenda.conectar_meta("mi-marca", "SECRETO", "9")
        self.assertEqual(self.nube.credenciales["mi-marca/instagram"]["token"], "SECRETO")
        for archivo in self.agenda.almacen.carpeta.rglob("*.json"):
            self.assertNotIn("SECRETO", archivo.read_text(encoding="utf-8"))

    def test_una_red_no_puede_estar_en_dos_cuentas(self):
        self.agenda.guardar_cuenta({"nombre": "Otra"})
        with self.assertRaisesRegex(Invalido, "ya está conectada"):
            self.agenda._guardar_red("otra", "youtube", {}, "x", "youtube")

    def test_no_desconecta_con_algo_programado(self):
        p = self.agenda.guardar(self.datos())
        self.agenda.agendar(p["id"])
        with self.assertRaises(Invalido):
            self.agenda.desconectar("mi-marca", "instagram")

    def test_google_exige_el_estado_que_salio_de_aqui(self):
        with self.assertRaises(Invalido):
            conexiones.PermisosGoogle().terminar({}, "inventado", "codigo", "")


class Servidor(Base):
    def setUp(self):
        super().setUp()
        self.web = servidor.crear(self.agenda, 0)
        self.puerto = self.web.server_address[1]
        self.web.RequestHandlerClass.puerto = self.puerto
        threading.Thread(target=self.web.serve_forever, daemon=True).start()
        self.addCleanup(self.web.server_close)
        self.addCleanup(self.web.shutdown)

    def pedir(self, metodo, ruta, cuerpo=None, **cabeceras):
        c = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=5)
        self.addCleanup(c.close)
        c.request(metodo, ruta, cuerpo, {k.replace("_", "-"): v for k, v in cabeceras.items()})
        r = c.getresponse()
        return r.status, r.read()

    def test_abre_el_panel(self):
        self.assertEqual(self.pedir("GET", "/")[0], 200)
        self.assertEqual(self.pedir("GET", "/api/resumen")[0], 200)

    def test_rechaza_a_otra_web(self):
        self.assertEqual(self.pedir("POST", "/api/cuentas", '{"nombre":"x"}')[0], 403)
        self.assertEqual(self.pedir("GET", "/api/resumen", Host="malo.com")[0], 403)

    def test_no_sale_de_su_carpeta(self):
        for ruta in ("/../servidor.py", "/..%2fservidor.py", "/videos/../cuentas.json"):
            self.assertIn(self.pedir("GET", ruta)[0], (400, 404))

    def test_sube_y_sirve_el_video_por_tramos(self):
        codigo, cuerpo = self.pedir("POST", "/api/videos", MP4, X_Agenda="1")
        self.assertEqual(codigo, 200)
        codigo, tramo = self.pedir("GET", f"/videos/{json.loads(cuerpo)['archivo']}", Range="bytes=4-7")
        self.assertEqual((codigo, tramo), (206, b"ftyp"))

    def test_los_errores_se_explican(self):
        codigo, cuerpo = self.pedir("POST", "/api/publicaciones", "{}", X_Agenda="1")
        self.assertEqual((codigo, json.loads(cuerpo)["error"]), (400, "Elige una cuenta"))


if __name__ == "__main__":
    unittest.main()
