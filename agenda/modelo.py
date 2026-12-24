"""Qué es una cuenta, qué es una publicación y qué se acepta en cada una."""
import re
import secrets
import unicodedata
from datetime import datetime, timedelta, timezone

REDES = {
    # `imagenes`: cuántas admite un carrusel; 0 es que solo acepta video
    "instagram": {"nombre": "Instagram", "texto": 2200, "imagenes": 10},
    "facebook": {"nombre": "Facebook", "texto": 5000, "imagenes": 10},
    "youtube": {"nombre": "YouTube", "texto": 5000, "imagenes": 0},
    "tiktok": {"nombre": "TikTok", "texto": 2200, "imagenes": 35},
}
TITULO = 100                      # tope de YouTube
VIDEO = 1024 ** 3                 # 1 GB, el tope de los reels
IMAGEN = 8 * 1024 ** 2            # 8 MB, el tope de Instagram
PROPORCION = (0.8, 1.92)          # Instagram: de 4:5 vertical a 1.91:1 horizontal
ANTICIPACION = timedelta(minutes=2)


class Invalido(Exception):
    """Un dato que hay que corregir. Su mensaje se enseña tal cual en el panel."""


def ahora():
    return datetime.now(timezone.utc)


def a_fecha(texto):
    """Convierte `2026-12-26T01:00:00Z` en fecha. Todo se guarda en UTC y el navegador enseña la hora local."""
    try:
        fecha = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        raise Invalido("Esa fecha no se entiende") from None
    if fecha.tzinfo is None:
        raise Invalido("A la fecha le falta la zona horaria")
    return fecha.astimezone(timezone.utc).replace(microsecond=0)


def a_texto(fecha):
    return fecha.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def identificador(nombre):
    """«Fe en Bloques» → «fe-en-bloques»."""
    plano = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plano).strip("-")[:40]


def largo(texto):
    """Las redes cuentan un emoji como dos caracteres (unidades UTF-16)."""
    return len(texto.encode("utf-16-le")) // 2


def cuenta(datos, anterior=None):
    nombre = str(datos.get("nombre", "")).strip()
    if not nombre or not identificador(nombre):
        raise Invalido("Ponle nombre a la cuenta")
    color = str(datos.get("color", "#3b6ea5"))
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise Invalido("Ese color no es válido")
    return {
        "id": anterior["id"] if anterior else identificador(nombre),
        "nombre": nombre[:60],
        "color": color,
        "ia": bool(datos.get("ia")),        # valores con los que nace cada publicación de esta cuenta
        "ninos": bool(datos.get("ninos")),
        "redes": anterior["redes"] if anterior else {},
    }


def _imagenes(lista):
    """Las imágenes en su orden: una es una foto y varias, un carrusel. Vacía es None."""
    if not isinstance(lista or [], list):
        raise Invalido("Las imágenes vienen mal escritas")
    limpias = []
    for i in lista or []:
        if not isinstance(i, dict) or not re.fullmatch(r"[a-z0-9-]+\.jpg", str(i.get("archivo", ""))):
            raise Invalido("Falta una de las imágenes")
        limpias.append({"archivo": i["archivo"], "nombre": str(i.get("nombre", ""))[:120], "bytes": int(i.get("bytes") or 0)})
    if len({i["archivo"] for i in limpias}) != len(limpias):
        raise Invalido("Hay una imagen repetida")
    return limpias or None


def medios(publicacion, red=None):
    """Los archivos que salen en una red, en orden: su video, sus imágenes propias o las de todas las redes."""
    if publicacion.get("video"):
        return [publicacion["video"]]
    propias = publicacion["redes"].get(red, {}).get("imagenes") if red else None
    return propias or publicacion["imagenes"]


def mismos(una, otra):
    """Si dos publicaciones salen con el mismo video o las mismas imágenes."""
    return [m["archivo"] for m in medios(una)] == [m["archivo"] for m in medios(otra)]


def archivos(publicacion):
    """Los nombres de todo lo que usa una publicación, sin repetir."""
    grupos = [medios(publicacion), *(medios(publicacion, red) for red in publicacion["redes"])]
    return list(dict.fromkeys(m["archivo"] for grupo in grupos for m in grupo))


def publicacion(datos, cuentas, anterior=None):
    """Revisa y ordena una publicación. Las redes que ya se atendieron no cambian: `anterior` manda en ellas."""
    if datos.get("cuenta") not in cuentas:
        raise Invalido("Elige una cuenta")
    titulo = str(datos.get("titulo", "")).strip()
    texto = str(datos.get("texto", "")).strip()
    if not titulo:
        raise Invalido("Ponle título: YouTube lo usa y a ti te sirve para encontrarla")
    if largo(titulo) > TITULO or re.search(r"[<>]", titulo):
        raise Invalido(f"El título admite hasta {TITULO} caracteres, sin < ni >")
    video, imagenes = datos.get("video") or {}, _imagenes(datos.get("imagenes"))
    if video and imagenes:
        raise Invalido("Elige un video o imágenes, no las dos cosas")
    if not imagenes and not re.fullmatch(r"[a-z0-9-]+\.mp4", str(video.get("archivo", ""))):
        raise Invalido("Falta el video o la imagen")

    redes = {}
    for red, destino in (datos.get("redes") or {}).items():
        if red not in REDES:
            raise Invalido(f"No conozco la red «{red}»")
        propio = str(destino.get("texto") or "").strip() or None
        if largo(propio or texto) > REDES[red]["texto"]:
            raise Invalido(f"El texto pasa de los {REDES[red]['texto']} caracteres de {REDES[red]['nombre']}")
        if red == "youtube" and re.search(r"[<>]", propio or texto):
            raise Invalido("YouTube no acepta < ni > en el texto")
        cuando = a_fecha(destino.get("cuando"))
        redes[red] = {"cuando": a_texto(cuando), "texto": propio, "programada": False}
        if imagenes:
            tope = REDES[red]["imagenes"]
            if not tope:
                raise Invalido(f"{REDES[red]['nombre']} solo acepta videos")
            redes[red]["imagenes"] = _imagenes(destino.get("imagenes"))
            if len(redes[red]["imagenes"] or imagenes) > tope:
                raise Invalido(f"{REDES[red]['nombre']} admite hasta {tope} imágenes")
    if not redes:
        raise Invalido("Marca al menos una red")

    return {
        "id": anterior["id"] if anterior else ahora().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3),
        "cuenta": datos["cuenta"],
        "titulo": titulo,
        "texto": texto,
        "video": None if imagenes else {"archivo": video["archivo"], "nombre": str(video.get("nombre", ""))[:120],
                                        "bytes": int(video.get("bytes") or 0)},
        "imagenes": imagenes,
        "ia": bool(datos.get("ia")),
        "ninos": bool(datos.get("ninos")),
        "redes": redes,
    }
