"""Cómo se publica un video en cada red.

Cada función recibe un `Trabajo` y devuelve `{"id": ..., "enlace": ...}`. Todas siguen el mismo orden:

  1. comprobar que la credencial es de la cuenta correcta,
  2. entregar el video a la red,
  3. llamar a `trabajo.antes_de_publicar()`,
  4. hacer la única petición que publica.

El paso 3 separa lo que se puede repetir sin riesgo de lo que no. Un error antes de él es un `Fallo`;
si después la red no contesta, es un `Dudoso`: el video pudo haber salido y repetirlo lo duplicaría.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

VERSION_GRAPH = os.environ.get("VERSION_GRAPH", "v26.0")
GRAPH = f"https://graph.facebook.com/{VERSION_GRAPH}"
BUFFER = "https://api.buffer.com"
BUFFER_SUBIDAS = "https://uploads.buffer.com/uploads/url"

ESPERA = 15    # segundos entre consultas mientras la red procesa el video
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
    ia: bool                                # el video lleva contenido hecho con IA
    ninos: bool                             # declarado como hecho para niños (YouTube)
    bytes: int                              # tamaño del video
    abrir: Callable[[], Any]                # devuelve el video como flujo de lectura
    enlace_temporal: Callable[[], str]      # URL firmada y con caducidad, para que la red lo descargue
    antes_de_publicar: Callable[[], None]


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
    datos = {"media_type": "REELS", "video_url": trabajo.enlace_temporal(), "caption": trabajo.texto,
             "share_to_feed": "true", "access_token": token}
    if trabajo.ia:
        datos["is_ai_generated"] = "true"
    contenedor, _ = pedir(f"{GRAPH}/{ig}/media", datos)
    consulta = f"{GRAPH}/{contenedor['id']}?" + urllib.parse.urlencode(
        {"fields": "status_code,status", "access_token": token})
    for _ in range(CONSULTAS):
        estado, _ = pedir(consulta)
        if estado.get("status_code") == "FINISHED":
            break
        if estado.get("status_code") in ("ERROR", "EXPIRED"):
            raise Rechazado(f"Instagram no aceptó el video: {estado.get('status', 'sin detalle')}")
        time.sleep(ESPERA)
    else:
        raise Fallo("Instagram no terminó de procesar el video a tiempo")
    trabajo.antes_de_publicar()
    medio, _ = pedir_publicar(f"{GRAPH}/{ig}/media_publish",
                              {"creation_id": contenedor["id"], "access_token": token})
    return {"id": medio["id"], "enlace": _enlace_instagram(medio["id"], token)}


def _enlace_instagram(medio, token):
    """El enlace es un extra: si no se consigue, la publicación sigue siendo buena."""
    try:
        r, _ = pedir(f"{GRAPH}/{medio}?" + urllib.parse.urlencode({"fields": "permalink", "access_token": token}))
        return r.get("permalink")
    except Fallo:
        return None


def facebook(trabajo, credencial):
    token, _ = _pagina(credencial)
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


# ── TikTok, a través de Buffer ───────────────────────────────────────────────────────────────────
# TikTok no aprueba apps hechas para subir videos a las cuentas propias, y lo que publica una app sin
# aprobar se queda en privado. Buffer sí está aprobado y su API publica en público.

def _buffer(clave, consulta, variables, publica=False):
    r, _ = (pedir_publicar if publica else pedir)(
        BUFFER, json.dumps({"query": consulta, "variables": variables}).encode(),
        {"Authorization": f"Bearer {clave}", "Content-Type": "application/json"})
    if r.get("errors"):
        error = r["errors"][0]
        codigo = (error.get("extensions") or {}).get("code")
        mensaje = f"Buffer: {error.get('message', 'sin detalle')}"
        if publica and codigo in (None, "UNEXPECTED"):
            raise Dudoso(mensaje)
        raise (Rechazado if codigo in ("UNAUTHORIZED", "FORBIDDEN", "NOT_FOUND") else Fallo)(mensaje)
    return r["data"]


def _canal_buffer(credencial):
    datos = _buffer(credencial["clave"], "query($o: OrganizationId!) { channels(input: {organizationId: $o}) "
                    "{ id service } }", {"o": credencial["organizacion"]})
    if not any(c["id"] == credencial["canal_id"] and c["service"] == "tiktok" for c in datos["channels"]):
        raise Rechazado("ese TikTok ya no está conectado en Buffer")


def tiktok(trabajo, credencial):
    _canal_buffer(credencial)
    clave, organizacion = credencial["clave"], credencial["organizacion"]
    recurso, _ = pedir(BUFFER_SUBIDAS, json.dumps({
        "url": trabajo.enlace_temporal(),
        "metadata": {"filename": "video.mp4", "organizationId": organizacion}}).encode(),
        {"Authorization": f"Bearer {clave}", "Content-Type": "application/json", "Prefer": "wait=60"})
    for _ in range(CONSULTAS):
        if recurso.get("status") == "ready":
            break
        if recurso.get("status") == "failed":
            raise Fallo("Buffer no pudo leer el video")
        time.sleep(ESPERA)
        datos = _buffer(clave, "query($i: AssetsInput!) { assets(input: $i) { edges { node { id status } } } }",
                        {"i": {"organizationId": organizacion, "ids": [recurso["id"]]}})
        recurso = next((n["node"] for n in datos["assets"]["edges"]), recurso)
    else:
        raise Fallo("Buffer no terminó de recibir el video a tiempo")

    trabajo.antes_de_publicar()
    creado = _buffer(clave, "mutation($p: CreatePostInput!) { createPost(input: $p) { "
                     "... on PostActionSuccess { post { id } } ... on MutationError { message } } }",
                     {"p": {"channelId": credencial["canal_id"], "text": trabajo.texto,
                            "schedulingType": "automatic", "mode": "shareNow",
                            "assets": [{"video": {"id": recurso["id"]}}],
                            "metadata": {"tiktok": {"isAiGenerated": trabajo.ia}}}}, publica=True)["createPost"]
    if not creado.get("post"):
        raise Rechazado(f"Buffer: {creado.get('message', 'no aceptó la publicación')}")
    return _seguir_en_buffer(clave, creado["post"]["id"])


def _seguir_en_buffer(clave, ident):
    """Buffer acepta primero y publica después: se pregunta hasta que TikTok conteste."""
    for _ in range(CONSULTAS):
        try:
            post = _buffer(clave, "query($p: PostInput!) { post(input: $p) { status externalLink error { message } } }",
                           {"p": {"id": ident}})["post"]
        except Fallo:
            post = {}  # la publicación ya está en marcha: no poder preguntar no la cancela
        if post.get("status") == "sent":
            return {"id": ident, "enlace": post.get("externalLink")}
        if post.get("status") == "error":
            raise Rechazado(f"TikTok: {(post.get('error') or {}).get('message', 'no aceptó el video')}")
        time.sleep(ESPERA)
    raise Dudoso("Buffer aceptó el video, pero TikTok todavía no confirma")


# ── Registro ─────────────────────────────────────────────────────────────────────────────────────

PUBLICAR = {"instagram": instagram, "facebook": facebook, "youtube": youtube, "tiktok": tiktok}
COMPROBAR = {"instagram": _instagram_correcto, "facebook": _pagina, "youtube": _token_youtube, "tiktok": _canal_buffer}
