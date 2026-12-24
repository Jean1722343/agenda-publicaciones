"""Función de AWS Lambda que publica UN video, UNA imagen o UN carrusel en UNA red.

EventBridge Scheduler la despierta a la hora exacta con:

    {"publicacion": "<id>", "red": "instagram", "cuando": "2026-12-26T01:00:00Z"}

Lo que lee y escribe en S3:

    publicaciones/<id>.json    la escribe el panel; aquí solo se lee
    videos/<id>.mp4            el video, o las imágenes en videos/<id>/…jpg;
                               se borran cuando ya salió en todas sus redes
    estado/<id>/<red>.json     qué pasó; lo escribe solo esta función

**Nunca se publica dos veces.** Scheduler puede entregar el mismo aviso más de una vez, así que lo primero
es crear el archivo de estado con una escritura condicional: S3 deja que lo cree solo una ejecución. Si la
función muere a medias, el estado se queda ahí y nadie repite la publicación sin que una persona lo decida.
"""
import json
import os
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

import redes

CUBETA = os.environ["CUBETA"]
TEMA = os.environ["TEMA"]
INTENTOS = 3
PAUSA = 20                  # segundos entre intentos
MARGEN_MS = 8 * 60 * 1000   # no se empieza otro intento con menos tiempo que este

s3 = boto3.client("s3", config=Config(signature_version="s3v4"))
ssm = boto3.client("ssm")
sns = boto3.client("sns")


def leer(clave):
    try:
        return json.loads(s3.get_object(Bucket=CUBETA, Key=clave)["Body"].read())
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            return None
        raise


def credencial(cuenta, red):
    """La credencial de una red. YouTube suma los datos de la app de Google, que comparten todas las cuentas."""
    def secreto(nombre):
        try:
            return json.loads(ssm.get_parameter(Name=f"/agenda/{nombre}", WithDecryption=True)["Parameter"]["Value"])
        except ssm.exceptions.ParameterNotFound:
            raise redes.Rechazado("la red no está conectada en el panel") from None
    datos = secreto(f"{cuenta}/{red}")
    return {**secreto("_app/google"), **datos} if red == "youtube" else datos


class Estado:
    """El archivo `estado/<id>/<red>.json` de esta ejecución."""

    def __init__(self, publicacion, red):
        self.clave = f"estado/{publicacion}/{red}.json"

    def reservar(self):
        """Devuelve False si otra ejecución ya se encargó."""
        try:
            self._escribir({"estado": "procesando"}, IfNoneMatch="*")
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] in ("PreconditionFailed", "ConditionalRequestConflict"):
                return False
            raise

    def poner(self, estado, **detalle):
        self._escribir({"estado": estado, **detalle})

    def _escribir(self, datos, **extra):
        s3.put_object(Bucket=CUBETA, Key=self.clave, ContentType="application/json", **extra,
                      Body=json.dumps({**datos, "momento": int(time.time())}, ensure_ascii=False).encode())


def handler(evento, contexto):
    if "comprobar" in evento:
        return comprobar(evento["comprobar"], evento["redes"])

    ident, red = evento["publicacion"], evento["red"]
    publicacion = leer(f"publicaciones/{ident}.json")
    destino = (publicacion or {}).get("redes", {}).get(red)
    if not destino or destino["cuando"] != evento["cuando"]:
        return {"resultado": "cancelada o movida de hora"}
    estado = Estado(ident, red)
    if not estado.reservar():
        return {"resultado": "ya atendida"}

    resultado, detalle = publicar(publicacion, red, destino, estado, contexto)
    estado.poner(resultado, **detalle)
    print(json.dumps({"publicacion": ident, "red": red, "resultado": resultado}))
    if resultado == "publicada":
        limpiar(publicacion)
    else:
        avisar(publicacion, red, resultado, detalle["error"])
    return {"resultado": resultado}


def firmar(clave):
    return s3.generate_presigned_url("get_object", Params={"Bucket": CUBETA, "Key": clave}, ExpiresIn=3600)


def publicar(publicacion, red, destino, estado, contexto):
    """Intenta publicar y devuelve `(resultado, detalle)`. Solo repite lo que es seguro repetir."""
    video = f"videos/{publicacion['id']}.mp4"
    imagenes = [] if publicacion.get("video") else destino.get("imagenes") or publicacion["imagenes"]
    en_el_ultimo_paso = False

    def antes_de_publicar():
        nonlocal en_el_ultimo_paso
        en_el_ultimo_paso = True
        estado.poner("publicando")

    for intento in range(1, INTENTOS + 1):
        en_el_ultimo_paso = False
        try:
            trabajo = redes.Trabajo(
                texto=destino.get("texto") or publicacion["texto"], titulo=publicacion["titulo"],
                ia=publicacion["ia"], ninos=publicacion["ninos"],
                bytes=0 if imagenes else s3.head_object(Bucket=CUBETA, Key=video)["ContentLength"],
                abrir=lambda: s3.get_object(Bucket=CUBETA, Key=video)["Body"],
                enlace_temporal=lambda: firmar(video),
                imagenes=[firmar(f"videos/{publicacion['id']}/{i['archivo']}") for i in imagenes],
                antes_de_publicar=antes_de_publicar)
            return "publicada", redes.PUBLICAR[red](trabajo, credencial(publicacion["cuenta"], red))
        except redes.Dudoso as e:
            return "dudosa", {"error": str(e)}
        except redes.Rechazado as e:
            return "error", {"error": str(e)}
        except redes.Fallo as e:
            if intento == INTENTOS or contexto.get_remaining_time_in_millis() < MARGEN_MS:
                return "error", {"error": str(e)}
            time.sleep(PAUSA)
        except Exception as e:  # algo no previsto: solo es seguro si aún no se llegaba al último paso
            return ("dudosa" if en_el_ultimo_paso else "error"), {"error": f"fallo interno ({type(e).__name__})"}


def limpiar(publicacion):
    """Borra el video o las imágenes si ya salió en todas sus redes. Lo demás se conserva como historial."""
    estados = [leer(f"estado/{publicacion['id']}/{red}.json") for red in publicacion["redes"]]
    if all(e and e["estado"] == "publicada" for e in estados):
        base = f"videos/{publicacion['id']}"
        grupos = [publicacion.get("imagenes"), *(d.get("imagenes") for d in publicacion["redes"].values())]
        for clave in [f"{base}.mp4", *{f"{base}/{i['archivo']}" for grupo in grupos for i in grupo or []}]:
            s3.delete_object(Bucket=CUBETA, Key=clave)


def avisar(publicacion, red, resultado, error):
    consejo = ("Pudo haberse publicado: revisa la cuenta antes de repetirlo." if resultado == "dudosa"
               else "No se publicó. Corrígelo y pulsa «Reintentar» en el panel.")
    sns.publish(TopicArn=TEMA, Subject="Agenda: una publicacion necesita revision",
                Message=f"«{publicacion['titulo']}» · {publicacion['cuenta']} · {red}\n{error}\n\n{consejo}")


def comprobar(cuenta, lista):
    """Prueba las credenciales sin publicar nada. La usa el botón «Comprobar» del panel."""
    resultado = {}
    for red in lista:
        if red == "_imagenes":  # así sabe el panel si esta función ya publica imágenes
            resultado[red] = "bien"
            continue
        try:
            redes.COMPROBAR[red](credencial(cuenta, red))
            resultado[red] = "bien"
        except redes.Fallo as e:
            resultado[red] = str(e)
        except Exception as e:
            resultado[red] = f"fallo interno ({type(e).__name__})"
    return resultado
