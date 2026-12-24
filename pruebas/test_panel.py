"""El panel: reglas de las publicaciones, agendar y cancelar, y la puerta del servidor local."""
import http.client
import io
import json
import secrets
import tempfile
import threading
import time
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from agenda import celular, conexiones, modelo, nube, servidor
from agenda.agenda import Agenda
from agenda.almacen import Almacen
from agenda.modelo import Invalido

def jpg(ancho=1080, alto=1350):
    """Un JPEG con lo justo para medirlo."""
    medida = alto.to_bytes(2, "big") + ancho.to_bytes(2, "big")
    return b"\xff\xd8\xff\xe0\0\x04JF\xff\xc0\0\x0b\x08" + medida + b"\x01\x01\x11\0\xff\xda" + secrets.token_bytes(20)


MP4 = b"\0\0\0\x18ftypmp42" + b"\0" * 50


def en(minutos):
    return modelo.a_texto(modelo.ahora() + timedelta(minutes=minutos))


class NubeFalsa:
    def __init__(self):
        self.avisos, self.estado, self.credenciales, self.videos = {}, {}, {}, set()
        self.buzon, self.lista, self.reporte = set(), None, None
        self.al_dia = True

    def acepta_imagenes(self): return self.al_dia
    def subir_medios(self, p, ruta_de): self.videos.add(p["id"])
    def guardar_publicacion(self, p): self.ultima = json.loads(json.dumps(p))
    def programar(self, p, red): self.avisos[f"{p['id']}-{red}"] = p["redes"][red]["cuando"]
    def cancelar(self, ident, red): self.avisos.pop(f"{ident}-{red}", None)
    def borrar_publicacion(self, p): self.videos.discard(p["id"])
    def estados(self): return self.estado
    def poner_estado(self, ident, red, e): self.estado.setdefault(ident, {})[red] = e
    def borrar_estado(self, ident, red): del self.estado[ident][red]
    def guardar_credencial(self, nombre, valor): self.credenciales[nombre] = valor
    def borrar_credencial(self, nombre): self.credenciales.pop(nombre, None)
    def leer_buzon(self): return self.reporte
    def enlaces_buzon(self): return {"siguiente": "https://x", "reporte": "https://y"}

    def subir_al_buzon(self, ruta):
        self.buzon.add(ruta.name)
        return True

    def escribir_buzon(self, piezas, faltan):
        self.lista = piezas
        self.buzon &= faltan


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


    def imagen(self, ancho=1080, alto=1350):
        datos = jpg(ancho, alto)
        return {**self.agenda.almacen.recibir_imagen(io.BytesIO(datos), len(datos)), "nombre": "a.jpg"}

    def carrusel(self, cuantas=3, **cambios):
        return self.datos(**{"video": None, "imagenes": [self.imagen() for _ in range(cuantas)],
                             "redes": {"instagram": {"cuando": en(60)}, "tiktok": {"cuando": en(90)}}, **cambios})


class Imagenes(Base):
    def test_se_agenda_un_carrusel_en_su_orden(self):
        d = self.carrusel()
        p = self.agenda.guardar(d)
        self.agenda.agendar(p["id"])
        self.assertEqual([i["archivo"] for i in self.nube.ultima["imagenes"]], [i["archivo"] for i in d["imagenes"]])
        self.assertEqual((p["video"], list(self.nube.avisos)), (None, [f"{p['id']}-instagram"]))

    def test_con_la_funcion_vieja_no_se_agenda(self):
        self.nube.al_dia = False
        p = self.agenda.guardar(self.carrusel())
        with self.assertRaisesRegex(Invalido, "Actualízalo"):
            self.agenda.agendar(p["id"])
        self.assertEqual(self.nube.avisos, {})

    def test_cada_red_puede_llevar_las_suyas(self):
        suyas = [self.imagen(1080, 1920)]
        p = self.agenda.guardar(self.carrusel(redes={"instagram": {"cuando": en(60)}, "tiktok": {"cuando": en(90), "imagenes": suyas}}))
        self.assertEqual([len(modelo.medios(p, r)) for r in ("instagram", "tiktok")], [3, 1])
        self.assertEqual(len(modelo.archivos(p)), 4)
        self.agenda.borrar(p["id"])
        self.assertEqual(list(self.agenda.almacen.imagenes.iterdir()), [])

    def test_lo_que_ninguna_red_aceptaria(self):
        for cambios, motivo in (
                ({"video": self.video}, "no las dos"),
                ({"redes": {"youtube": {"cuando": en(60)}}}, "solo acepta videos"),
                ({"imagenes": []}, "Falta el video o la imagen"),
                ({"imagenes": [self.imagen(1080, 1920)]}, "Instagram no acepta la imagen 1"),
                ({"imagenes": [self.imagen() for _ in range(11)]}, "hasta 10"),
                ({"imagenes": [{"archivo": "i-no.jpg"}]}, "Falta una"),
                ({"imagenes": [{"archivo": "../cuentas.json"}]}, "Falta una")):
            with self.subTest(motivo), self.assertRaisesRegex(Invalido, motivo):
                self.agenda.guardar(self.carrusel(**cambios))

    def test_solo_acepta_jpg(self):
        for malo in (b"\x89PNG" * 9, b"\xff\xd8\xff", b"\xff\xd8" + b"\0" * 30):
            with self.assertRaises(Invalido):
                self.agenda.almacen.recibir_imagen(io.BytesIO(malo), len(malo))
        self.assertEqual(list(self.agenda.almacen.imagenes.iterdir()), [])

    def test_al_cambiar_las_imagenes_se_borran_las_viejas(self):
        p = self.agenda.guardar(self.carrusel())
        nuevas = self.carrusel(2)
        self.agenda.guardar(nuevas, p["id"])
        self.assertEqual({r.name for r in self.agenda.almacen.imagenes.iterdir()}, {i["archivo"] for i in nuevas["imagenes"]})

    def test_una_publicacion_guardada_antes_de_que_hubiera_imagenes(self):
        p = self.agenda.guardar(self.datos(redes={"tiktok": {"cuando": en(60)}}))
        del p["imagenes"]
        self.agenda.almacen.guardar_publicacion(p)
        self.agenda.agendar(p["id"])
        self.assertEqual(celular.Celular(self.agenda.almacen, self.nube, "adb").pasada_nube(), 1)
        self.agenda.guardar(self.datos(redes={"tiktok": {"cuando": en(70)}}), p["id"])
        self.assertTrue(self.agenda.almacen.ruta(self.video["archivo"]).exists())


class EnS3(Base):
    """Las claves que se escriben en la cubeta, que son las que busca la función."""

    def setUp(self):
        super().setUp()
        self.objetos = {}
        s3 = mock.Mock()
        s3.upload_file.side_effect = lambda ruta, _, clave, ExtraArgs: self.objetos.update({clave: Path(ruta).stat().st_size})
        s3.list_objects_v2.side_effect = lambda Bucket, Prefix: {"Contents": [{"Key": k, "Size": n} for k, n in self.objetos.items() if k.startswith(Prefix)]}
        s3.delete_object.side_effect = lambda Bucket, Key: self.objetos.pop(Key, None)
        self.s3 = s3
        with mock.patch.multiple(nube.Nube, _firma_v4=mock.Mock(), _paciencia=mock.Mock()):
            self.real = nube.Nube({"cubeta": "c"}, mock.Mock(client=lambda *_, **__: s3))

    def test_sube_las_de_cada_red_y_quita_las_cambiadas(self):
        d = self.carrusel(2, redes={"instagram": {"cuando": en(60)}, "tiktok": {"cuando": en(90), "imagenes": [self.imagen()]}})
        p = self.agenda.guardar(d)
        self.objetos[f"videos/{p['id']}/i-vieja.jpg"] = 1
        self.real.subir_medios(p, self.agenda.almacen.ruta)
        self.assertEqual(set(self.objetos), {f"videos/{p['id']}/{i['archivo']}" for i in d["imagenes"]})
        self.real.subir_medios(p, self.agenda.almacen.ruta)
        self.assertEqual(self.s3.upload_file.call_count, 2)
        self.real.borrar_publicacion(p)
        self.assertEqual(self.objetos, {})

    def test_el_buzon_lleva_un_enlace_por_imagen_que_falta(self):
        self.s3.generate_presigned_url.return_value = "https://firmada"
        self.objetos.update({"celular/i-b.jpg": 1, "celular/i-ya.jpg": 1, "celular/reporte.json": 1})
        self.real.escribir_buzon([{"archivo": "i-a.jpg", "bytes": 1, "imagenes": [{"archivo": "i-a.jpg", "bytes": 1}, {"archivo": "i-b.jpg", "bytes": 1}]}], {"i-b.jpg"})
        pieza, = json.loads(self.s3.put_object.call_args.kwargs["Body"])["piezas"]
        self.assertEqual([i.get("url") for i in pieza["imagenes"]], [None, "https://firmada"])
        self.assertEqual(set(self.objetos), {"celular/i-b.jpg", "celular/reporte.json"})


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
        with self.assertRaisesRegex(Invalido, "de video"):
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
        self.assertFalse(self.agenda.almacen.ruta(self.video["archivo"]).exists())

    def test_limites_de_texto(self):
        with self.assertRaisesRegex(Invalido, "Instagram"):
            self.agenda.guardar(self.datos(texto="a" * 2201))
        self.assertEqual(modelo.largo("🧱"), 2)

    def test_solo_acepta_mp4(self):
        with self.assertRaisesRegex(Invalido, "MP4"):
            self.agenda.almacen.recibir_video(io.BytesIO(b"<html>" * 9), 54)


class TikTok(Base):
    """TikTok lo publica la persona: el panel solo le pasa el video, por AWS o por el cable."""

    def setUp(self):
        super().setUp()
        self.archivos = {}  # lo que hay en el celular falso
        self.celular = celular.Celular(self.agenda.almacen, self.nube, "adb")

    def agendada(self, minutos=60):
        p = self.agenda.guardar(self.datos(redes={"tiktok": {"cuando": en(minutos)}}))
        self.agenda.agendar(p["id"])
        return p["id"]

    def estado(self):
        return self.agenda.resumen()["publicaciones"][0]["redes"]["tiktok"]["estado"]["estado"]

    def correr(self, *orden, limite=0):
        ruta = orden[-1].rsplit("/", 1)[-1]
        if orden[0] == "devices":
            return 0, "List of devices attached\nS1\tdevice\nS2\tunauthorized\n"
        if "pm" in orden:
            return 0, f"package:/x/{celular.APP}/base.apk"
        if orden[0] == "push":
            self.archivos[ruta] = Path(orden[1]).read_bytes()
        elif "mv" in orden:
            self.archivos[ruta] = self.archivos.pop(ruta + ".parte")
        elif ruta not in self.archivos:
            return 1, ""
        elif "stat" in orden:
            return 0, f"{len(self.archivos[ruta])}\n"
        elif "cat" in orden:
            return 0, self.archivos[ruta].decode()
        return 0, ""

    def por_cable(self):
        with mock.patch.object(self.celular, "_correr", self.correr):
            return self.celular.pasada_cable()

    def piezas(self):
        return json.loads(self.archivos["entrada.json"])["piezas"]

    def test_tiktok_no_despierta_a_aws(self):
        p = self.agenda.guardar(self.datos(redes={"instagram": {"cuando": en(60)}, "tiktok": {"cuando": en(60)}}))
        self.agenda.agendar(p["id"])
        self.assertEqual(list(self.nube.avisos), [f"{p['id']}-instagram"])

    def test_viaja_por_aws_y_se_borra_al_llegar(self):
        ident = self.agendada()
        self.assertEqual((self.nube.avisos, self.estado()), ({}, "por_enviar"))
        self.assertEqual(self.celular.pasada_nube(), 1)
        archivo = self.video["archivo"]
        self.assertEqual((self.nube.buzon, [p["id"] for p in self.nube.lista]), ({archivo}, [ident]))
        self.nube.reporte = json.dumps({"momento": 5, "tengo": [archivo], "publicados": {}}).encode()
        self.assertEqual(self.celular.pasada_nube(), 0)
        self.assertEqual((self.nube.buzon, self.estado()), (set(), "en_la_app"))

    def test_sin_cambios_no_vuelve_a_escribir_en_aws(self):
        self.agendada()
        self.celular.pasada_nube()
        self.nube.lista = None
        self.celular.pasada_nube()
        self.assertIsNone(self.nube.lista)
        with mock.patch("time.time", return_value=time.time() + celular.RENOVAR + 1):  # salvo para renovar los enlaces
            self.celular.pasada_nube()
        self.assertIsNotNone(self.nube.lista)

    def test_lo_publicado_se_apunta_y_se_puede_devolver(self):
        ident = self.agendada()
        self.nube.reporte = json.dumps({"momento": 5, "tengo": [], "publicados": {ident: 1, "ajeno": 1}}).encode()
        self.celular.pasada_nube()
        self.assertEqual((self.estado(), self.nube.lista), ("publicada", []))
        self.assertNotIn("ajeno", self.agenda.almacen.estados_tiktok())
        self.archivos["reporte.json"] = json.dumps({"momento": 4, "tengo": [], "publicados": {ident: 0}}).encode()
        self.por_cable()
        self.assertEqual(self.estado(), "publicada")  # ese reporte es más viejo
        self.archivos["reporte.json"] = json.dumps({"momento": 6, "tengo": [], "publicados": {ident: 0}}).encode()
        self.por_cable()
        self.assertEqual(([p["id"] for p in self.piezas()], self.estado()), ([ident], "en_la_app"))

    def test_cada_video_dice_de_que_cuenta_es(self):
        self.agenda.guardar_cuenta({"nombre": "Otra", "color": "#112233"})
        self.agenda.conectar_tiktok("otra", "otra.oficial")
        una = self.agendada()
        p = self.agenda.guardar(self.datos(cuenta="otra", redes={"tiktok": {"cuando": en(90)}}))
        self.agenda.agendar(p["id"])
        self.celular.pasada_nube()
        self.assertEqual({x["id"]: (x["cuenta"], x["usuario"]) for x in self.nube.lista},
                         {una: ("Mi Marca", "x"), p["id"]: ("Otra", "otra.oficial")})
        self.assertIn("#112233", [x["color"] for x in self.nube.lista])

    def test_por_cable_sin_aws(self):
        self.agenda.nube = self.celular.nube = None
        ident = self.agendada()
        self.assertEqual((self.por_cable(), [p["id"] for p in self.piezas()]), (1, [ident]))
        self.assertEqual((self.archivos[self.video["archivo"]], self.estado()), (MP4, "en_la_app"))
        self.assertEqual((self.por_cable(), self.celular.pasada_nube()), (0, 0))

    def test_lo_que_paso_por_cable_no_se_sube(self):
        self.agendada()
        self.archivos[self.video["archivo"]] = MP4  # ya estaba desde antes
        self.assertEqual(self.por_cable(), 0)
        self.assertEqual((self.celular.pasada_nube(), self.nube.buzon), (0, set()))

    def test_un_carrusel_llega_cuando_estan_todas_sus_imagenes(self):
        d = self.carrusel(redes={"tiktok": {"cuando": en(60)}})
        self.agenda.agendar(self.agenda.guardar(d)["id"])
        nombres = [i["archivo"] for i in d["imagenes"]]
        self.assertEqual(self.celular.pasada_nube(), 3)
        self.assertEqual([i["archivo"] for i in self.nube.lista[0]["imagenes"]], nombres)
        self.nube.reporte = json.dumps({"momento": 5, "tengo": nombres[:2], "publicados": {}}).encode()
        self.celular.pasada_nube()
        self.assertEqual((self.nube.buzon, self.estado()), ({nombres[2]}, "por_enviar"))
        self.assertEqual(self.por_cable(), 3)
        self.assertEqual((self.estado(), set(nombres) <= set(self.archivos)), ("en_la_app", True))

    def test_lo_cancelado_se_quita_del_celular(self):
        ident = self.agendada()
        self.celular.pasada_nube()
        self.agenda.cancelar(ident)
        self.celular.pasada_nube()
        self.assertEqual((self.nube.lista, self.nube.buzon), ([], set()))

    def test_avisa_cuando_ya_toca_publicarla(self):
        ident = self.agendada()
        self.por_cable()
        p = self.agenda.almacen.publicacion(ident)
        p["redes"]["tiktok"]["cuando"] = en(-5)
        self.agenda.almacen.guardar_publicacion(p)
        self.assertEqual(self.estado(), "te_toca")

    def test_conectar_solo_pide_el_usuario(self):
        self.agenda.conectar_tiktok("mi-marca", "mi.usuario")
        self.assertEqual((self.agenda.almacen.cuentas()["mi-marca"]["redes"]["tiktok"]["usuario"], self.nube.credenciales), ("mi.usuario", {}))
        with self.assertRaises(Invalido):
            self.agenda.conectar_tiktok("mi-marca", "con espacio")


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

    def test_sube_y_sirve_una_imagen(self):
        foto = jpg()
        codigo, cuerpo = self.pedir("POST", "/api/imagenes", foto, X_Agenda="1")
        self.assertEqual((codigo, json.loads(cuerpo)["ancho"]), (200, 1080))
        self.assertEqual(self.pedir("GET", f"/imagenes/{json.loads(cuerpo)['archivo']}"), (200, foto))
        self.assertEqual(self.pedir("POST", "/api/imagenes", b"no", X_Agenda="1")[0], 400)

    def test_los_errores_se_explican(self):
        codigo, cuerpo = self.pedir("POST", "/api/publicaciones", "{}", X_Agenda="1")
        self.assertEqual((codigo, json.loads(cuerpo)["error"]), (400, "Elige una cuenta"))


if __name__ == "__main__":
    unittest.main()
