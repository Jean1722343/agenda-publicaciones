"""Cómo se publica un video, una imagen o un carrusel en cada red.

Cada función recibe un `Trabajo` y devuelve `{"id": ..., "enlace": ...}`. Todas siguen el mismo orden:

  1. comprobar que la credencial es de la cuenta correcta,
  2. entregar el video o las imágenes a la red,
  3. llamar a `trabajo.antes_de_publicar()`,
  4. hacer la única petición que publica.

El paso 3 separa lo que se puede repetir sin riesgo de lo que no. Un error antes de él es un `Fallo`;
si después la red no contesta, es un `Dudoso`: pudo haber salido y repetirlo lo duplicaría.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

VERSION_GRAPH = os.environ.get("VERSION_GRAPH", "v26.0")
GRAPH = f"https://graph.facebook.com/{VERSION_GRAPH}"

ESPERA = 15    # segundos entre consultas mientras la red procesa un video
ESPERA_IMAGEN = 3
CONSULTAS = 20  # cuántas veces se pregunta antes de rendirse (5 minutos)


class Fallo(Exception):
    """No se publicó nada. Es seguro volver a intentarlo."""

    codigo = None


class Rechazado(Fallo):
    """No se publicó y repetirlo daría lo mismo: hay que corregir algo."""


class Dudoso(Exception):
    """Pudo haberse publicado. Nunca se reintenta solo."""


@dataclass
class Trabajo:
    texto: str
    titulo: str
    ia: bool                                # lleva contenido hecho con IA
    ninos: bool                             # declarado como hecho para niños (YouTube)
    bytes: int                              # tamaño del video; 0 si son imágenes
    abrir: Callable[[], Any]                # devuelve el video como flujo de lectura
    enlace_temporal: Callable[[], str]      # URL firmada y con caducidad, para que la red lo descargue
    antes_de_publicar: Callable[[], None]
    imagenes: list = field(default_factory=list)  # las URL firmadas, en orden: una es foto y varias, carrusel


# ── HTTP ─────────────────────────────────────────────────────────────────────────────────────────

def pedir(url, datos=None, cabeceras=None, metodo=None, limite=120):
    """Hace una petición y devuelve `(json, cabeceras)`.

    Los mensajes de error nunca incluyen la URL ni las cabeceras, porque pueden llevar la credencial.
    """
    if isinstance(datos, dict):
        datos = urllib.parse.urlencode(datos).encode()
    peticion = urllib.request.Request(url, data=datos, headers=cabeceras or {}, method=metodo)
    try:
        with urllib.request.urlopen(peticion, timeout=limite) as r:
            cuerpo = r.read()
            return (json.loads(cuerpo) if cuerpo else {}), dict(r.headers)
    except urllib.error.HTTPError as e:
        fallo = Fallo(f"HTTP {e.code}: {_mensaje(e)}")
        fallo.codigo = e.code
        raise fallo from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise Fallo(f"sin respuesta ({type(e).__name__})") from None


def _mensaje(error):
    try:
        contenido = json.loads(error.read()).get("error", {})
        return (contenido.get("message") if isinstance(contenido, dict) else str(contenido)) or "sin detalle"
    except Exception:
        return "sin detalle"


def pedir_publicar(*args, **kwargs):
    """La petición que publica. Un rechazo 4xx es claro; un 5xx o el silencio dejan la duda."""
    try:
        return pedir(*args, **kwargs)
    except Fallo as e:
        if e.codigo and 400 <= e.codigo < 500:
            raise
        raise Dudoso(str(e)) from None


# ── Meta: Instagram y Facebook ───────────────────────────────────────────────────────────────────

def _pagina(credencial):
    """Token de la página y el Instagram ligado a ella."""
    pagina, _ = pedir(f"{GRAPH}/{credencial['pagina_id']}?" + urllib.parse.urlencode({
        "fields": "access_token,instagram_business_account{id,username}", "access_token": credencial["token"]}))
    if not pagina.get("access_token"):
        raise Rechazado("Meta no dio acceso a la página: revisa los permisos del token")
    return pagina["access_token"], pagina.get("instagram_business_account") or {}


def _instagram_correcto(credencial):
    token, ig = _pagina(credencial)
    if ig.get("username", "").lower() != credencial["usuario"].lower():
        raise Rechazado(f"la página está ligada a @{ig.get('username', 'nadie')}, no a @{credencial['usuario']}")
    return token, ig["id"]


def instagram(trabajo, credencial):
    token, ig = _instagram_correcto(credencial)
    if len(trabajo.imagenes) > 1:  # cada imagen se entrega aparte y el texto va solo en el carrusel
        hijas = [_contenedor(ig, token, "la imagen", image_url=url, is_carousel_item="true") for url in trabajo.imagenes]
        datos = {"media_type": "CAROUSEL", "children": ",".join(hijas)}
    elif trabajo.imagenes:
        datos = {"image_url": trabajo.imagenes[0]}
    else:
        datos = {"media_type": "REELS", "video_url": trabajo.enlace_temporal(), "share_to_feed": "true"}
    if trabajo.ia:
        datos["is_ai_generated"] = "true"
    contenedor = _contenedor(ig, token, "las imágenes" if trabajo.imagenes else "el video", caption=trabajo.texto, **datos)
    trabajo.antes_de_publicar()
    medio, _ = pedir_publicar(f"{GRAPH}/{ig}/media_publish", {"creation_id": contenedor, "access_token": token})
    return {"id": medio["id"], "enlace": _enlace_meta(medio["id"], "permalink", token)}


def _contenedor(ig, token, que, **datos):
    """Entrega algo a Instagram y espera a que lo procese. Todavía no publica nada."""
    contenedor, _ = pedir(f"{GRAPH}/{ig}/media", {**datos, "access_token": token})
    consulta = f"{GRAPH}/{contenedor['id']}?" + urllib.parse.urlencode(
        {"fields": "status_code,status", "access_token": token})
    for _ in range(CONSULTAS):
        estado, _ = pedir(consulta)
        if estado.get("status_code") == "FINISHED":
            return contenedor["id"]
        if estado.get("status_code") in ("ERROR", "EXPIRED"):
            raise Rechazado(f"Instagram no aceptó {que}: {estado.get('status', 'sin detalle')}")
        time.sleep(ESPERA if "video_url" in datos else ESPERA_IMAGEN)
    raise Fallo(f"Instagram no terminó de procesar {que} a tiempo")


def _enlace_meta(ident, campo, token):
    """El enlace es un extra: si no se consigue, la publicación sigue siendo buena."""
    try:
        r, _ = pedir(f"{GRAPH}/{ident}?" + urllib.parse.urlencode({"fields": campo, "access_token": token}))
        return r.get(campo)
    except Fallo:
        return None


def facebook(trabajo, credencial):
    token, _ = _pagina(credencial)
    if trabajo.imagenes:
        return _fotos_facebook(trabajo, credencial["pagina_id"], token)
    destino = f"{GRAPH}/{credencial['pagina_id']}/video_reels"
    inicio, _ = pedir(destino, {"upload_phase": "start", "access_token": token})
    subida = inicio.get("upload_url") or f"https://rupload.facebook.com/video-upload/{VERSION_GRAPH}/{inicio['video_id']}"
    pedir(subida, trabajo.abrir(), {
        "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(trabajo.bytes),
        "Content-Length": str(trabajo.bytes), "Content-Type": "application/octet-stream"}, limite=300)
    trabajo.antes_de_publicar()
    pedir_publicar(destino, {"upload_phase": "finish", "video_id": inicio["video_id"], "video_state": "PUBLISHED",
                             "description": trabajo.texto, "access_token": token})
    return {"id": inicio["video_id"], "enlace": f"https://www.facebook.com/reel/{inicio['video_id']}"}


def _fotos_facebook(trabajo, pagina, token):
    """Sube cada foto sin publicarla y luego hace una sola publicación con todas, en su orden."""
    fotos = [pedir(f"{GRAPH}/{pagina}/photos", {"url": url, "published": "false", "access_token": token})[0]["id"]
             for url in trabajo.imagenes]
    datos = {"message": trabajo.texto, "access_token": token}
    datos.update({f"attached_media[{n}]": json.dumps({"media_fbid": foto}) for n, foto in enumerate(fotos)})
    trabajo.antes_de_publicar()
    r, _ = pedir_publicar(f"{GRAPH}/{pagina}/feed", datos)
    return {"id": r["id"], "enlace": _enlace_meta(r["id"], "permalink_url", token) or f"https://www.facebook.com/{r['id']}"}


# ── YouTube ──────────────────────────────────────────────────────────────────────────────────────

def _token_youtube(credencial):
    """Cambia la credencial permanente por una de una hora y comprueba que sea del canal esperado."""
    r, _ = pedir("https://oauth2.googleapis.com/token", {
        "client_id": credencial["client_id"], "client_secret": credencial["client_secret"],
        "refresh_token": credencial["refresh_token"], "grant_type": "refresh_token"})
    token = r["access_token"]
    canales, _ = pedir("https://youtube.googleapis.com/youtube/v3/channels?part=id&mine=true",
                       cabeceras={"Authorization": f"Bearer {token}"})
    if credencial["canal_id"] not in [c["id"] for c in canales.get("items", [])]:
        raise Rechazado("la credencial de Google no es del canal esperado")
    return token


def youtube(trabajo, credencial):
    if trabajo.imagenes:
        raise Rechazado("YouTube solo acepta videos")
    token = _token_youtube(credencial)
    ficha = {"snippet": {"title": trabajo.titulo, "description": trabajo.texto, "categoryId": "24"},
             "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": trabajo.ninos,
                        "containsSyntheticMedia": trabajo.ia}}
    _, cabeceras = pedir(
        "https://youtube.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        json.dumps(ficha).encode(),
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
         "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(trabajo.bytes)})
    destino = next((v for k, v in cabeceras.items() if k.lower() == "location"), None)
    if not destino:
        raise Fallo("YouTube no abrió la subida")
    trabajo.antes_de_publicar()  # en YouTube, terminar de subir ES publicar
    r, _ = pedir_publicar(destino, trabajo.abrir(),
                          {"Content-Type": "video/mp4", "Content-Length": str(trabajo.bytes)}, "PUT", 600)
    if r.get("status", {}).get("privacyStatus", "public") != "public":  # algunos canales lo fuerzan
        raise Dudoso(f"YouTube recibió el video pero no lo dejó público: https://youtu.be/{r['id']}")
    return {"id": r["id"], "enlace": f"https://youtu.be/{r['id']}"}


# ── Registro ─────────────────────────────────────────────────────────────────────────────────────

PUBLICAR = {"instagram": instagram, "facebook": facebook, "youtube": youtube}
COMPROBAR = {"instagram": _instagram_correcto, "facebook": _pagina, "youtube": _token_youtube}
