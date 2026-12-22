"""La función de AWS, con S3 y las redes simuladas. Lo que más importa: nunca publicar dos veces."""
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).parent.parent / "aws" / "funcion"))
os.environ.update(CUBETA="cubeta", TEMA="tema", AWS_DEFAULT_REGION="us-east-1")
with mock.patch("boto3.client"):
    import publicar
import redes

CUANDO = "2026-12-26T01:00:00Z"
EVENTO = {"publicacion": "p1", "red": "instagram", "cuando": CUANDO}


class S3:
    """S3 en memoria, con la escritura condicional que usa la función para reservar."""

    def __init__(self):
        self.objetos = {}

    def get_object(self, Bucket, Key):
        if Key not in self.objetos:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": io.BytesIO(self.objetos[Key])}

    def put_object(self, Bucket, Key, Body, ContentType=None, IfNoneMatch=None):
        if IfNoneMatch == "*" and Key in self.objetos:
            raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        self.objetos[Key] = Body

    def head_object(self, Bucket, Key):
        return {"ContentLength": len(self.objetos[Key])}

    def delete_object(self, Bucket, Key):
        self.objetos.pop(Key, None)

    def generate_presigned_url(self, *_, **__):
        return "https://firmada"


class Contexto:
    def get_remaining_time_in_millis(self):
        return 900_000


class Funcion(unittest.TestCase):
    def setUp(self):
        self.s3 = S3()
        self.poner("publicaciones/p1.json", {
            "id": "p1", "cuenta": "demo", "titulo": "T", "texto": "general", "ia": True, "ninos": False,
            "redes": {"instagram": {"cuando": CUANDO, "texto": "propio"}, "facebook": {"cuando": CUANDO, "texto": None}}})
        self.s3.objetos["videos/p1.mp4"] = b"video"
        self.sns = mock.Mock()
        self.publicadas = []
        self.falla = []  # excepciones que dará la red, en orden
        parches = [mock.patch.object(publicar, "s3", self.s3), mock.patch.object(publicar, "sns", self.sns),
                   mock.patch.object(publicar, "credencial", lambda *_: {"token": "SECRETO"}),
                   mock.patch.object(publicar.time, "sleep"),
                   mock.patch.dict(redes.PUBLICAR, {r: self.red(r) for r in redes.PUBLICAR})]
        for p in parches:
            p.start()
            self.addCleanup(p.stop)

    def poner(self, clave, datos):
        self.s3.objetos[clave] = json.dumps(datos).encode()

    def red(self, nombre):
        def publica(trabajo, _):
            if self.falla:
                error = self.falla.pop(0)
                if error.args and error.args[0] == "tarde":
                    trabajo.antes_de_publicar()
                raise error
            trabajo.antes_de_publicar()
            self.publicadas.append((nombre, trabajo.texto))
            return {"id": "1", "enlace": "https://x"}
        return publica

    def correr(self, **cambios):
        return publicar.handler({**EVENTO, **cambios}, Contexto())["resultado"]

    def estado(self, red="instagram"):
        return json.loads(self.s3.objetos[f"estado/p1/{red}.json"])["estado"]

    def test_publica_solo_la_red_pedida_y_con_su_texto(self):
        self.assertEqual(self.correr(), "publicada")
        self.assertEqual(self.publicadas, [("instagram", "propio")])
        self.assertIn("videos/p1.mp4", self.s3.objetos)  # todavía falta Facebook

    def test_borra_el_video_cuando_salio_en_todas(self):
        self.correr()
        self.correr(red="facebook")
        self.assertEqual(self.publicadas[1], ("facebook", "general"))
        self.assertNotIn("videos/p1.mp4", self.s3.objetos)

    def test_un_aviso_repetido_no_publica_dos_veces(self):
        self.correr()
        self.assertEqual(self.correr(), "ya atendida")
        self.assertEqual(len(self.publicadas), 1)

    def test_una_ejecucion_cortada_no_se_repite(self):
        self.poner("estado/p1/instagram.json", {"estado": "publicando", "momento": 0})
        self.assertEqual(self.correr(), "ya atendida")
        self.assertEqual(self.publicadas, [])

    def test_un_aviso_viejo_se_ignora_si_cambio_la_hora(self):
        self.assertIn("cancelada", self.correr(cuando="2026-12-25T01:00:00Z"))
        self.assertEqual(self.publicadas, [])

    def test_un_fallo_seguro_se_reintenta(self):
        self.falla = [redes.Fallo("a"), redes.Fallo("b")]
        self.assertEqual(self.correr(), "publicada")
        self.assertEqual(len(self.publicadas), 1)

    def test_se_rinde_a_los_tres_intentos_y_avisa(self):
        self.falla = [redes.Fallo("a")] * 3
        self.assertEqual(self.correr(), "error")
        self.sns.publish.assert_called_once()

    def test_lo_dudoso_no_se_reintenta(self):
        self.falla = [redes.Dudoso("tarde")]
        self.assertEqual(self.correr(), "dudosa")
        self.assertEqual((self.publicadas, self.estado()), ([], "dudosa"))

    def test_un_error_inesperado_al_publicar_es_dudoso(self):
        self.falla = [KeyError("tarde")]
        self.assertEqual(self.correr(), "dudosa")

    def test_un_error_inesperado_antes_de_publicar_es_error(self):
        self.falla = [KeyError("temprano")]
        self.assertEqual(self.correr(), "error")


class Redes(unittest.TestCase):
    """Las peticiones que recibe cada red, con `pedir` simulado."""

    def setUp(self):
        self.llamadas = []
        self.respuestas = []
        self.avisos = []

        def pedir(url, datos=None, cabeceras=None, metodo=None, limite=120):
            self.llamadas.append((url, datos))
            r = self.respuestas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r if isinstance(r, tuple) else (r, {})
        for p in (mock.patch.object(redes, "pedir", pedir), mock.patch.object(redes.time, "sleep")):
            p.start()
            self.addCleanup(p.stop)
        self.trabajo = redes.Trabajo("texto", "titulo", True, False, 5, lambda: io.BytesIO(b"video"),
                                     lambda: "https://firmada", lambda: self.avisos.append(len(self.llamadas)))

    def http(self, codigo):
        e = redes.Fallo(f"HTTP {codigo}")
        e.codigo = codigo
        return e

    META = {"token": "t", "pagina_id": "9", "usuario": "demo"}
    PAGINA = {"access_token": "p", "instagram_business_account": {"id": "7", "username": "demo"}}

    def test_instagram_avisa_justo_antes_de_publicar(self):
        self.respuestas = [self.PAGINA, {"id": "c"}, {"status_code": "IN_PROGRESS"}, {"status_code": "FINISHED"},
                           {"id": "m"}, {"permalink": "https://i"}]
        self.assertEqual(redes.instagram(self.trabajo, self.META), {"id": "m", "enlace": "https://i"})
        self.assertEqual(self.avisos, [4])
        self.assertTrue(self.llamadas[4][0].endswith("/media_publish"))

    def test_instagram_equivocado_no_publica(self):
        self.respuestas = [{"access_token": "p", "instagram_business_account": {"id": "7", "username": "otra"}}]
        with self.assertRaises(redes.Rechazado):
            redes.instagram(self.trabajo, self.META)
        self.assertEqual(self.avisos, [])

    def test_sin_respuesta_al_publicar_queda_en_duda(self):
        self.respuestas = [self.PAGINA, {"id": "c"}, {"status_code": "FINISHED"}, redes.Fallo("sin respuesta")]
        with self.assertRaises(redes.Dudoso):
            redes.instagram(self.trabajo, self.META)

    def test_un_rechazo_claro_al_publicar_se_puede_repetir(self):
        self.respuestas = [self.PAGINA, {"id": "c"}, {"status_code": "FINISHED"}, self.http(400)]
        with self.assertRaises(redes.Fallo):
            redes.instagram(self.trabajo, self.META)

    def test_facebook(self):
        self.respuestas = [self.PAGINA, {"video_id": "v", "upload_url": "https://sube"}, {}, {"success": True}]
        self.assertEqual(redes.facebook(self.trabajo, self.META)["id"], "v")
        self.assertEqual(self.avisos, [3])

    def test_youtube(self):
        credencial = {"client_id": "a", "client_secret": "b", "refresh_token": "c", "canal_id": "UC"}
        self.respuestas = [{"access_token": "t"}, {"items": [{"id": "UC"}]}, ({}, {"Location": "https://sube"}), {"id": "v"}]
        self.assertEqual(redes.youtube(self.trabajo, credencial)["enlace"], "https://youtu.be/v")
        self.assertEqual(json.loads(self.llamadas[2][1])["status"]["containsSyntheticMedia"], True)

    def test_youtube_en_privado_no_cuenta_como_publicado(self):
        credencial = {"client_id": "a", "client_secret": "b", "refresh_token": "c", "canal_id": "UC"}
        self.respuestas = [{"access_token": "t"}, {"items": [{"id": "UC"}]}, ({}, {"Location": "https://sube"}),
                           {"id": "v", "status": {"privacyStatus": "private"}}]
        with self.assertRaisesRegex(redes.Dudoso, "público"):
            redes.youtube(self.trabajo, credencial)

    def test_youtube_de_otro_canal_no_publica(self):
        credencial = {"client_id": "a", "client_secret": "b", "refresh_token": "c", "canal_id": "UC"}
        self.respuestas = [{"access_token": "t"}, {"items": [{"id": "OTRO"}]}]
        with self.assertRaises(redes.Rechazado):
            redes.youtube(self.trabajo, credencial)

    BUFFER = {"clave": "k", "organizacion": "o", "canal_id": "c"}
    CANALES = {"data": {"channels": [{"id": "c", "service": "tiktok"}]}}

    def test_tiktok_espera_a_que_salga(self):
        self.respuestas = [
            self.CANALES, {"id": "a", "status": "processing"},
            {"data": {"assets": {"edges": [{"node": {"id": "a", "status": "ready"}}]}}},
            {"data": {"createPost": {"post": {"id": "p"}}}}, {"data": {"post": {"status": "sending"}}},
            {"data": {"post": {"status": "sent", "externalLink": "https://t"}}}]
        self.assertEqual(redes.tiktok(self.trabajo, self.BUFFER)["enlace"], "https://t")
        entrada = json.loads(self.llamadas[3][1])["variables"]["p"]
        self.assertEqual((entrada["mode"], entrada["metadata"]["tiktok"]["isAiGenerated"]), ("shareNow", True))

    def test_tiktok_rechazado_por_buffer(self):
        self.respuestas = [self.CANALES, {"id": "a", "status": "ready"}, {"data": {"createPost": {"message": "límite"}}}]
        with self.assertRaisesRegex(redes.Rechazado, "límite"):
            redes.tiktok(self.trabajo, self.BUFFER)

    def test_tiktok_sin_confirmar_queda_en_duda(self):
        self.respuestas = [self.CANALES, {"id": "a", "status": "ready"}, {"data": {"createPost": {"post": {"id": "p"}}}}]
        self.respuestas += [{"data": {"post": {"status": "sending"}}}] * redes.CONSULTAS
        with self.assertRaises(redes.Dudoso):
            redes.tiktok(self.trabajo, self.BUFFER)


if __name__ == "__main__":
    unittest.main()
