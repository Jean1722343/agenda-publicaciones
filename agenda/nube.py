"""Lo que el panel hace en AWS: subir videos e imágenes, crear los avisos del reloj y guardar credenciales.

El panel usa un usuario de IAM que solo alcanza los recursos de esta agenda (ver `aws/plantilla.yaml`).
"""
import configparser
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

from .modelo import a_fecha, a_texto, medios

PERFIL = "agenda-publicaciones"
TIPOS = {".mp4": "video/mp4", ".jpg": "image/jpeg"}


def conectar_aws(archivo, carpeta):
    """Lee el `agenda-aws.json` del instalador: la llave va a `~/.aws/credentials` y el resto a `datos/`."""
    datos = json.loads(Path(archivo).read_text(encoding="utf-8"))
    ruta = Path(os.environ.get("AWS_SHARED_CREDENTIALS_FILE", Path.home() / ".aws" / "credentials"))
    ruta.parent.mkdir(parents=True, exist_ok=True)
    credenciales = configparser.RawConfigParser()
    credenciales.read(ruta, encoding="utf-8")
    credenciales[PERFIL] = {"aws_access_key_id": datos["id"], "aws_secret_access_key": datos["secreto"]}
    with ruta.open("w", encoding="utf-8") as f:
        credenciales.write(f)
    try:
        ruta.chmod(0o600)
    except OSError:
        pass
    Path(carpeta).mkdir(parents=True, exist_ok=True)
    (Path(carpeta) / "nube.json").write_text(
        json.dumps({k: datos[k] for k in ("region", "cubeta", "funcion", "rol_reloj")}, indent=2), encoding="utf-8")


def abrir(carpeta):
    """La nube configurada, o None si todavía no se conecta AWS."""
    ruta = Path(carpeta) / "nube.json"
    return Nube(json.loads(ruta.read_text(encoding="utf-8"))) if ruta.exists() else None


class Nube:
    def __init__(self, config, sesion=None):
        if sesion is None:
            import boto3  # se carga solo si hay AWS: el panel también funciona sin él
            sesion = boto3.Session(profile_name=PERFIL, region_name=config["region"])
        self.config = config
        self.cubeta = config["cubeta"]
        self.s3 = sesion.client("s3")
        self.firma = sesion.client("s3", config=self._firma_v4())
        self.reloj = sesion.client("scheduler")
        self.ssm = sesion.client("ssm")
        self.funcion = sesion.client("lambda", config=self._paciencia())
        self._con_imagenes = False
        self._estados = {}  # {clave: (etag, contenido)}: solo se vuelve a bajar lo que cambió

    @staticmethod
    def _firma_v4():
        from botocore.config import Config
        return Config(signature_version="s3v4", s3={"addressing_style": "virtual"})

    @staticmethod
    def _paciencia():
        from botocore.config import Config
        return Config(read_timeout=120, retries={"max_attempts": 0})

    # ── Publicar a la hora ──
    def subir_medios(self, publicacion, ruta_de):
        """El video va en `videos/<id>.mp4` y las imágenes en `videos/<id>/`. TikTok no pasa por aquí."""
        base = f"videos/{publicacion['id']}"
        if publicacion["video"]:
            return self._subir(ruta_de(publicacion["video"]["archivo"]), f"{base}.mp4")
        nombres = {m["archivo"] for red in publicacion["redes"] if red != "tiktok" for m in medios(publicacion, red)}
        for nombre in sorted(nombres):
            self._subir(ruta_de(nombre), f"{base}/{nombre}")
        self._vaciar(f"{base}/", nombres)  # las que se cambiaron por otras

    def _subir(self, ruta, clave):
        """Lo sube si no estaba ya con el mismo tamaño. Devuelve si hizo falta."""
        r = self.s3.list_objects_v2(Bucket=self.cubeta, Prefix=clave)
        if any(o["Key"] == clave and o["Size"] == ruta.stat().st_size for o in r.get("Contents", [])):
            return False
        self.s3.upload_file(str(ruta), self.cubeta, clave, ExtraArgs={"ContentType": TIPOS[ruta.suffix]})
        return True

    def _vaciar(self, carpeta, menos=()):
        """Borra los videos y las imágenes de una carpeta, salvo los de `menos`."""
        r = self.s3.list_objects_v2(Bucket=self.cubeta, Prefix=carpeta)
        for clave in [o["Key"] for o in r.get("Contents", [])]:
            nombre = clave.removeprefix(carpeta)
            if nombre.endswith(tuple(TIPOS)) and nombre not in menos:
                self.s3.delete_object(Bucket=self.cubeta, Key=clave)

    def guardar_publicacion(self, publicacion):
        """TikTok se queda fuera: la función borra los archivos cuando salió en todas las redes que conoce."""
        publicacion = {**publicacion, "redes": {r: d for r, d in publicacion["redes"].items() if r != "tiktok"}}
        self.s3.put_object(Bucket=self.cubeta, Key=f"publicaciones/{publicacion['id']}.json",
                           ContentType="application/json",
                           Body=json.dumps(publicacion, ensure_ascii=False).encode())

    def programar(self, publicacion, red):
        """Crea un aviso que suena una vez, despierta a la función y se borra solo."""
        cuando = publicacion["redes"][red]["cuando"]
        self.reloj.create_schedule(
            GroupName="agenda", Name=f"{publicacion['id']}-{red}",
            ScheduleExpression=f"at({cuando.rstrip('Z')})", ScheduleExpressionTimezone="UTC",
            FlexibleTimeWindow={"Mode": "OFF"}, ActionAfterCompletion="DELETE",
            Target={"Arn": self.config["funcion"], "RoleArn": self.config["rol_reloj"],
                    "Input": json.dumps({"publicacion": publicacion["id"], "red": red, "cuando": cuando}),
                    "RetryPolicy": {"MaximumRetryAttempts": 5, "MaximumEventAgeInSeconds": 3600}})

    def cancelar(self, ident, red):
        try:
            self.reloj.delete_schedule(GroupName="agenda", Name=f"{ident}-{red}")
        except self.reloj.exceptions.ResourceNotFoundException:
            pass  # ya sonó o ya se había cancelado

    def borrar_publicacion(self, publicacion):
        ident = publicacion["id"]
        claves = [f"publicaciones/{ident}.json", f"videos/{ident}.mp4"]
        claves += [f"estado/{ident}/{red}.json" for red in publicacion["redes"]]
        for clave in claves:
            self.s3.delete_object(Bucket=self.cubeta, Key=clave)
        self._vaciar(f"videos/{ident}/")

    # ── El buzón del celular ──
    # `celular/lista.json` lo escribe el panel y `celular/reporte.json` lo escribe la app.
    def leer_buzon(self):
        try:
            return self.s3.get_object(Bucket=self.cubeta, Key="celular/reporte.json")["Body"].read()
        except self.s3.exceptions.NoSuchKey:
            return None

    def subir_al_buzon(self, ruta):
        return self._subir(ruta, f"celular/{ruta.name}")

    def escribir_buzon(self, piezas, faltan):
        """Deja la lista con un enlace para cada archivo que falta, y borra los que el celular ya no necesita."""
        def con_enlace(m):
            return {**m, "url": self._firmar("get_object", f"celular/{m['archivo']}")} if m["archivo"] in faltan else m
        lista = {"hecha": int(time.time() * 1000), **self.enlaces_buzon(), "piezas": [
            {**p, "imagenes": [con_enlace(i) for i in p["imagenes"]]} if "imagenes" in p else con_enlace(p)
            for p in piezas]}
        self.s3.put_object(Bucket=self.cubeta, Key="celular/lista.json", ContentType="application/json",
                           Body=json.dumps(lista, ensure_ascii=False).encode())
        self._vaciar("celular/", faltan)

    def enlaces_buzon(self):
        """Con esto la app lee la próxima lista y deja su reporte, sin tener llaves de AWS."""
        return {"siguiente": self._firmar("get_object", "celular/lista.json"),
                "reporte": self._firmar("put_object", "celular/reporte.json")}

    def _firmar(self, accion, clave):
        return self.firma.generate_presigned_url(accion, Params={"Bucket": self.cubeta, "Key": clave},
                                                 ExpiresIn=7 * 24 * 3600)  # el máximo que permite S3

    # ── Qué pasó ──
    def estados(self):
        """`{id: {red: {...}}}` de todo lo que la función ya atendió."""
        actuales = {}
        for pagina in self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.cubeta, Prefix="estado/"):
            for o in pagina.get("Contents", []):
                actuales[o["Key"]] = o["ETag"]
        nuevas = [k for k, etag in actuales.items() if self._estados.get(k, (None,))[0] != etag]

        def bajar(clave):
            return clave, json.loads(self.s3.get_object(Bucket=self.cubeta, Key=clave)["Body"].read())
        with ThreadPoolExecutor(8) as hilos:
            for clave, contenido in hilos.map(bajar, nuevas):
                self._estados[clave] = (actuales[clave], contenido)

        resultado = {}
        for clave in actuales:
            _, ident, archivo = clave.split("/")
            resultado.setdefault(ident, {})[archivo.removesuffix(".json")] = self._estados[clave][1]
        return resultado

    def poner_estado(self, ident, red, estado):
        self.s3.put_object(Bucket=self.cubeta, Key=f"estado/{ident}/{red}.json", ContentType="application/json",
                           Body=json.dumps(estado, ensure_ascii=False).encode())

    def borrar_estado(self, ident, red):
        self.s3.delete_object(Bucket=self.cubeta, Key=f"estado/{ident}/{red}.json")

    # ── Credenciales ──
    def guardar_credencial(self, nombre, valor):
        self.ssm.put_parameter(Name=f"/agenda/{nombre}", Value=json.dumps(valor), Type="SecureString", Overwrite=True)

    def borrar_credencial(self, nombre):
        try:
            self.ssm.delete_parameter(Name=f"/agenda/{nombre}")
        except self.ssm.exceptions.ParameterNotFound:
            pass

    def app_google(self):
        try:
            r = self.ssm.get_parameter(Name="/agenda/_app/google", WithDecryption=True)
            return json.loads(r["Parameter"]["Value"])
        except self.ssm.exceptions.ParameterNotFound:
            return None

    def comprobar(self, cuenta, redes):
        """Le pide a la función que pruebe las credenciales, sin publicar."""
        r = self.funcion.invoke(FunctionName=self.config["funcion"],
                                Payload=json.dumps({"comprobar": cuenta, "redes": redes}).encode())
        if r.get("FunctionError"):
            raise RuntimeError("La función de AWS falló al comprobar las cuentas")
        return json.loads(r["Payload"].read())


    def acepta_imagenes(self):
        """Si la función instalada en AWS es de antes de que hubiera imágenes, no sabría publicarlas."""
        if not self._con_imagenes:
            self._con_imagenes = self.comprobar("_", ["_imagenes"]).get("_imagenes") == "bien"
        return self._con_imagenes


def en_un_minuto(ahora):
    """La hora más próxima que acepta el reloj, para los reintentos."""
    return a_texto(a_fecha(a_texto(ahora + timedelta(seconds=90))))
