"""Pasos para conectar cada red. Ninguno pide contraseñas: se inicia sesión en la página oficial.

Las respuestas de este módulo se quedan en memoria; la credencial se guarda cifrada en AWS.
"""
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request

from .modelo import Invalido

GRAPH = "https://graph.facebook.com/v26.0"
PERMISOS_YOUTUBE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"


def _pedir(quien, url, datos=None, cabeceras=None):
    if isinstance(datos, dict):
        datos = urllib.parse.urlencode(datos).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, datos, cabeceras or {}), timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise Invalido(f"{quien} no aceptó la credencial (HTTP {e.code})") from None
    except (urllib.error.URLError, OSError, ValueError):
        raise Invalido(f"No se pudo hablar con {quien}. Revisa tu internet") from None


# ── Meta ──
def paginas_de_meta(token):
    """Páginas de Facebook que alcanza el token, con el Instagram ligado a cada una."""
    r = _pedir("Meta", f"{GRAPH}/me/accounts?" + urllib.parse.urlencode({
        "fields": "id,name,instagram_business_account{username}", "limit": 100, "access_token": token}))
    return [{"id": p["id"], "nombre": p["name"],
             "instagram": (p.get("instagram_business_account") or {}).get("username")} for p in r.get("data", [])]


# ── TikTok, a través de Buffer ──
def _buffer(clave, consulta, variables=None):
    r = _pedir("Buffer", "https://api.buffer.com", json.dumps({"query": consulta, "variables": variables or {}}).encode(),
               {"Authorization": f"Bearer {clave}", "Content-Type": "application/json"})
    if r.get("errors"):
        raise Invalido("Buffer no aceptó la clave o le faltan permisos")
    return r["data"]


def canales_de_tiktok(clave):
    organizaciones = _buffer(clave, "{ account { organizations { id } } }")["account"]["organizations"]
    canales = []
    for o in organizaciones:
        r = _buffer(clave, "query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name service } }",
                    {"o": o["id"]})
        canales += [{"id": c["id"], "usuario": c["name"], "organizacion": o["id"]}
                    for c in r["channels"] if c["service"] == "tiktok"]
    return canales


# ── YouTube ──
class PermisosGoogle:
    """Inicio de sesión con Google. `estado` liga la respuesta con la petición que salió de este panel."""

    def __init__(self):
        self.pendientes = {}

    def enlace(self, app, cuenta, regreso):
        estado = secrets.token_urlsafe(24)
        self.pendientes = {estado: cuenta}
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
            "client_id": app["client_id"], "redirect_uri": regreso, "response_type": "code", "scope": PERMISOS_YOUTUBE,
            "access_type": "offline", "prompt": "consent select_account", "state": estado})

    def terminar(self, app, estado, codigo, regreso):
        """Devuelve `(cuenta, credencial, nombre del canal)`."""
        cuenta = self.pendientes.pop(estado, None)
        if not cuenta or not codigo:
            raise Invalido("Google no autorizó la cuenta. Vuelve a intentarlo desde el panel")
        r = _pedir("Google", "https://oauth2.googleapis.com/token", {
            "client_id": app["client_id"], "client_secret": app["client_secret"], "code": codigo,
            "redirect_uri": regreso, "grant_type": "authorization_code"})
        if not r.get("refresh_token"):
            raise Invalido("Google no dio un permiso permanente. Vuelve a intentarlo")
        canales = _pedir("YouTube", "https://youtube.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
                         cabeceras={"Authorization": f"Bearer {r['access_token']}"}).get("items", [])
        if not canales:
            raise Invalido("Esa cuenta de Google no tiene canal de YouTube")
        canal = canales[0]
        nombre = canal["snippet"].get("customUrl") or canal["snippet"]["title"]
        return cuenta, {"refresh_token": r["refresh_token"], "canal_id": canal["id"]}, nombre.lstrip("@")
