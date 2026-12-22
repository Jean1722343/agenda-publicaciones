"""Dibuja los diagramas de la documentación, con el formato de las arquitecturas de referencia de AWS.

    python docs/diagramas/dibujar.py

Los iconos de los servicios son dibujos propios con los colores de cada categoría de AWS.
"""
import re
from html import escape
from pathlib import Path

AQUI = Path(__file__).parent
COMPUTO, ALMACEN, INTEGRACION, SEGURIDAD = "#ED7100", "#7AA116", "#E7157B", "#DD344C"
TINTA, GRIS, REGION = "#232F3E", "#5A6B86", "#00A4A6"
LOGOS = dict(re.findall(r"^  (\w+): '(M[^']+)'", (AQUI.parents[1] / "agenda/web/iconos.js").read_text("utf-8"), re.M))
COLOR_LOGO = {"instagram": "#D6336C", "facebook": "#1877F2", "youtube": "#FF0033", "tiktok": "#111111"}

# Trazos en una rejilla de 48, blancos sobre el color del servicio
DIBUJOS = {
    "s3": '<ellipse cx="24" cy="13" rx="14" ry="4.5"/><path d="M10 13l4 23c.5 2 4.500 3.500 10 3.500s9.500-1.500 10-3.500l4-23M24 24l14.500 5.500c2 1 .5 3-2.500 2.500"/><circle cx="24" cy="24" r="1.800"/>',
    "reloj": '<path d="M8 12h27v9M8 12v24h13M8 19h27M15 8v7M28 8v7"/><circle cx="31.500" cy="31.500" r="9"/><path d="M31.500 26v6l4 2.500"/>',
    "lambda": '<path d="M15 9h7l13 30h6M23.500 20L14 39H8l12.500-24"/>',
    "parametros": '<path d="M9 11h22v8M9 11v27h12M14 18h12M14 24h7"/><rect x="24" y="27" width="16" height="12" rx="1.500"/><path d="M27.500 27v-3.500a4.500 4.500 0 0 1 9 0V27M32 32v3"/>',
    "sns": '<circle cx="13" cy="24" r="4.500"/><path d="M17.500 24H29M17 21.500L30 12M17 26.500L30 36"/><circle cx="34" cy="10.500" r="4"/><circle cx="34" cy="24" r="4"/><circle cx="34" cy="37.500" r="4"/>',
    "cloudwatch": '<path d="M8 9v30h32M13 32l7-9 6 5 11-15"/><circle cx="37" cy="13" r="2.500"/>',
    "llave": '<circle cx="17" cy="24" r="8"/><path d="M25 24h16v6M35 24v5"/><circle cx="17" cy="24" r="2"/>',
    "persona": '<circle cx="24" cy="15" r="7"/><path d="M9 40c1-10 7-14 15-14s14 4 15 14z"/>',
    "panel": '<rect x="6" y="9" width="36" height="24" rx="2"/><path d="M18 40h12M24 33v7M21 16v10l8-5z"/>',
    "chrome": '<rect x="6" y="9" width="36" height="30" rx="2"/><path d="M6 17h36M11 13h.1M15 13h.1M19 13h.1"/><path d="M19 23l10 5-10 5z"/>',
    "correo": '<rect x="7" y="12" width="34" height="24" rx="2"/><path d="M8 14l16 12 16-12"/>',
    "mundo": '<circle cx="24" cy="24" r="17"/><path d="M7 24h34M24 7c-12 10-12 24 0 34M24 7c12 10 12 24 0 34"/>',
    "espera": '<circle cx="24" cy="24" r="16"/><path d="M24 14v10l7 5"/>',
    "revisar": '<circle cx="21" cy="21" r="12"/><path d="M30 30l10 10M16 21l4 4 7-8"/>',
    "formulario": '<rect x="10" y="7" width="28" height="34" rx="2"/><path d="M16 15h16M16 22h16M16 29h9M28 33l3 3 6-7"/>',
}


RAYAS = ' stroke-dasharray="6 5"'


class Lienzo:
    def __init__(self, ancho, alto, titulo, detalle):
        self.ancho, self.alto, self.fondo, self.lineas, self.encima = ancho, alto, [], [], []
        self.titulo = titulo
        self.texto(40, 52, titulo, 28, peso=700)
        self.texto(40, 80, detalle, 16, GRIS)

    def texto(self, x, y, t, tam=15, color=TINTA, ancla="start", peso=400, donde=None):
        (self.encima if donde is None else donde).append(
            f'<text x="{x}" y="{y}" font-size="{tam}" fill="{color}" text-anchor="{ancla}" font-weight="{peso}">{escape(t)}</text>')

    def grupo(self, x, y, w, h, nombre, color=TINTA, rayas=False, nube=False, fondo="none"):
        self.fondo.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fondo}" stroke="{color}" stroke-width="1.6"'
                          f'{RAYAS if rayas else ""}/>')
        if nube:  # la pestaña con el icono de la esquina
            self.fondo.append(f'<rect x="{x}" y="{y}" width="34" height="34" fill="{color}"/><g transform="translate({x + 5} {y + 6}) scale(.5)" '
                              + ('fill="none" stroke="#fff" stroke-width="3.500"><path d="M12 35h25a8 8 0 0 0 1-16 13 13 0 0 0-25-2 9 9 0 0 0-1 18z"/></g>' if nube == "nube" else
                                 'fill="none" stroke="#fff" stroke-width="3.500"><path d="M12 6v36M12 9h24l-6 8 6 8H12"/></g>'))
        self.texto(x + (44 if nube else 12), y + 23, nombre, 15, color, peso=600, donde=self.fondo)

    def nodo(self, x, y, dibujo, nombre, detalle="", color=None):
        """Un icono centrado en (x, y) con su nombre debajo."""
        if dibujo in COLOR_LOGO:
            self.encima.append(f'<rect x="{x - 32}" y="{y - 32}" width="64" height="64" fill="#fff"/>'
                               f'<path transform="translate({x - 24} {y - 24}) scale(2)" d="{LOGOS[dibujo]}" fill="{COLOR_LOGO[dibujo]}"/>')
        elif color:
            self.encima.append(f'<rect x="{x - 32}" y="{y - 32}" width="64" height="64" fill="{color}"/><g transform="translate({x - 26} {y - 26}) scale(1.083)" '
                               f'fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{DIBUJOS[dibujo]}</g>')
        else:
            self.encima.append(f'<rect x="{x - 32}" y="{y - 32}" width="64" height="64" fill="#fff"/><g transform="translate({x - 29} {y - 29}) scale(1.21)" '
                               f'fill="none" stroke="{TINTA}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{DIBUJOS[dibujo]}</g>')
        for i, linea in enumerate(nombre.split("\n")):
            self.texto(x, y + 52 + i * 18, linea, 15, ancla="middle", peso=600)
        for i, linea in enumerate(detalle.split("\n") if detalle else []):
            self.texto(x, y + 52 + len(nombre.split("\n")) * 18 + i * 16, linea, 13, GRIS, "middle")

    def flecha(self, *puntos, rayas=False, doble=False, color=TINTA):
        camino = "M" + "L".join(f"{x} {y}" for x, y in puntos)
        punta = {TINTA: "p", SEGURIDAD: "r"}.get(color, "g")
        inicio = f' marker-start="url(#{punta})"' if doble else ""
        self.lineas.append(f'<path d="{camino}" fill="none" stroke="{color}" stroke-width="1.8"{RAYAS if rayas else ""} '
                           f'marker-end="url(#{punta})"{inicio}/>')

    def rotulo(self, x, y, t, ancla="middle", color=GRIS):
        self.texto(x, y, t, 13, color, ancla)

    def paso(self, x, y, n):
        self.encima.append(f'<circle cx="{x}" cy="{y}" r="13" fill="{TINTA}"/>')
        self.texto(x, y + 5, str(n), 14, "#fff", "middle", 700)

    def leyenda(self, x, y, ancho, pasos, letras):
        for n, t in enumerate(pasos, 1):
            self.paso(x + 13, y + 9, n)
            linea, lineas = "", []
            for palabra in t.split():
                if len(linea) + len(palabra) > letras:
                    lineas.append(linea)
                    linea = ""
                linea = f"{linea} {palabra}".strip()
            for i, l in enumerate([*lineas, linea]):
                self.texto(x + 40, y + 14 + i * 20, l, 15)
            y += 20 * (len(lineas) + 1) + 20
        return y

    def guardar(self, archivo):
        punta = lambda i, c: (f'<marker id="{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
                              f'<path d="M0 0L10 5 0 10z" fill="{c}"/></marker>')
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.ancho} {self.alto}" role="img" aria-label="{escape(self.titulo)}" '
               f'font-family="\'Amazon Ember\', Arial, Helvetica, sans-serif"><defs>{punta("p", TINTA)}{punta("r", SEGURIDAD)}{punta("g", "#1B7742")}</defs>'
               f'<rect width="100%" height="100%" fill="#fff"/>' + "\n".join([*self.fondo, *self.lineas, *self.encima]) + "</svg>\n")
        (AQUI / archivo).write_text(svg, "utf-8", newline="\n")


def arquitectura():
    d = Lienzo(1640, 1000, "Agenda Publicaciones en AWS", "Un video sale en cada red a su hora, con la computadora apagada")
    d.grupo(40, 350, 255, 490, "Tu computadora", GRIS)
    d.grupo(330, 120, 610, 720, "AWS Cloud", TINTA, nube="nube")
    d.grupo(355, 175, 560, 640, "Región", REGION, rayas=True, nube="region")
    d.grupo(1020, 175, 150, 465, "Redes", GRIS, rayas=True)

    d.flecha((215, 250), (215, 428)); d.paso(215, 325, 1)
    d.flecha((250, 450), (312, 450), (312, 280), (424, 280), doble=True); d.paso(312, 365, 2)
    d.rotulo(386, 270, "video")
    d.flecha((250, 470), (424, 470)); d.paso(362, 470, 3)
    d.flecha((250, 490), (312, 490), (312, 670), (424, 670), rayas=True); d.rotulo(388, 660, "permisos")
    d.flecha((490, 470), (624, 470)); d.paso(556, 470, 4)
    d.flecha((490, 280), (660, 280), (660, 434)); d.paso(660, 330, 5)
    d.flecha((490, 670), (660, 670), (660, 560)); d.rotulo(575, 660, "permisos cifrados")
    d.flecha((696, 470), (985, 470), (985, 285), (1058, 285)); d.flecha((985, 425), (1058, 425)); d.flecha((985, 470), (985, 565), (1058, 565)); d.paso(870, 470, 6)
    d.flecha((696, 452), (780, 452), (780, 390)); d.flecha((696, 488), (780, 488), (780, 634)); d.paso(780, 560, 7)
    d.flecha((816, 670), (985, 670), (985, 730), (1058, 730))
    d.flecha((215, 800), (215, 915), (1058, 915)); d.paso(610, 915, 8)
    d.rotulo(760, 905, "programado hasta 10 días antes")

    d.nodo(215, 180, "persona", "Tú")
    d.nodo(215, 470, "panel", "Panel", "127.0.0.1:4340\nborradores y videos")
    d.nodo(215, 700, "chrome", "Chrome", "tu sesión de TikTok,\nun perfil por cuenta")
    d.flecha((215, 565), (215, 664))
    d.nodo(456, 280, "s3", "Amazon S3", "videos, textos\ny estados", ALMACEN)
    d.nodo(456, 470, "reloj", "EventBridge\nScheduler", "un aviso por red", INTEGRACION)
    d.nodo(456, 670, "parametros", "Parameter Store", "Systems Manager", INTEGRACION)
    d.nodo(660, 470, "lambda", "AWS Lambda", "agenda-publicar", COMPUTO)
    d.nodo(780, 290, "cloudwatch", "CloudWatch", "registros y alarma", INTEGRACION)
    d.nodo(780, 670, "sns", "Amazon SNS", "si algo no sale", INTEGRACION)
    d.nodo(1095, 285 - 20, "instagram", "Instagram"); d.nodo(1095, 425 - 15, "facebook", "Facebook"); d.nodo(1095, 565 - 15, "youtube", "YouTube")
    d.nodo(1095, 740, "correo", "Tu correo"); d.nodo(1095, 905, "tiktok", "TikTok Studio")

    d.leyenda(1215, 175, 390, [
        "Eliges el video, las redes y la hora. Mientras no agendes, todo se queda en tu computadora.",
        "Al agendar, el panel sube el video y sus datos a S3. De ahí lee después cómo le fue en cada red.",
        "Crea un aviso por red en EventBridge Scheduler. Esperar no cuesta nada.",
        "A la hora exacta, el aviso despierta a la función.",
        "La función confirma que la hora sigue siendo la misma, reserva la red para no publicar dos veces y toma el permiso cifrado.",
        "Publica por la API oficial y guarda el enlace. Cuando sale en todas, borra el video de S3.",
        "Si algo falla, se registra y te llega un correo. Lo dudoso no se repite solo: lo decides tú.",
        "TikTok va aparte: el panel llena TikTok Studio con tu sesión, y TikTok lo publica a la hora.",
    ], 49)
    d.guardar("arquitectura.svg")


def tiktok():
    d = Lienzo(1640, 560, "Cómo se programa en TikTok", "Lo hace tu computadora, una sola vez por video; después ya puedes apagarla")
    d.grupo(40, 120, 1230, 270, "Tu computadora", GRIS)
    xs = [150, 380, 610, 840, 1070]
    nodos = [("panel", "Agendas", "queda en espera"), ("espera", "Reparto", "revisa qué está a\nmenos de 10 días"), ("revisar", "Comprueba\nla cuenta", "si no es la tuya,\nno sube nada"),
             ("formulario", "Llena TikTok Studio", "video, texto, etiqueta\nde IA, día y hora"), ("chrome", "Relee y programa", "pulsa una sola vez")]
    for i, (x, (dib, n, t)) in enumerate(zip(xs, nodos), 1):
        if i > 1:
            d.flecha((xs[i - 2] + 40, 220), (x - 40, 220))
        d.nodo(x, 220, dib, n, t)
        d.paso(x - 36, 184, i)
    d.flecha((1110, 220), (1398, 220)); d.rotulo(1330, 208, "programado")
    d.nodo(1440, 220, "tiktok", "TikTok", "lo publica a la hora,\ncon todo apagado")
    d.flecha((840, 350), (840, 455), color=SEGURIDAD, rayas=True)
    d.texto(840, 482, "Si un dato no coincide, se detiene y guarda una captura", 15, SEGURIDAD, "middle", 600)
    d.texto(840, 504, "Nada se programa: puedes reintentar sin riesgo", 14, GRIS, "middle")
    d.guardar("tiktok.svg")


def seguridad():
    d = Lienzo(1640, 640, "Quién puede leer cada credencial", "El panel guarda los permisos de tus redes, pero no puede volver a leerlos")
    d.grupo(40, 120, 260, 440, "Tu computadora", GRIS)
    d.grupo(380, 120, 850, 440, "AWS Cloud", TINTA, nube="nube")
    d.flecha((210, 250), (464, 250)); d.rotulo(340, 240, "su llave")
    d.flecha((536, 235), (824, 235), color="#1B7742"); d.rotulo(680, 225, "escribe los permisos", color="#1B7742")
    d.flecha((824, 265), (536, 265), color=SEGURIDAD, rayas=True); d.rotulo(680, 284, "no los puede leer", color=SEGURIDAD)
    d.flecha((860, 420), (860, 345), color="#1B7742", doble=False); d.rotulo(874, 388, "lee y descifra", "start", "#1B7742")
    d.flecha((500, 335), (500, 450), (824, 450), color="#1B7742"); d.rotulo(660, 440, "solo puede despertarla", color="#1B7742")
    d.flecha((896, 450), (1398, 450)); d.rotulo(1310, 440, "HTTPS")
    d.nodo(170, 250, "panel", "Panel", "solo en 127.0.0.1")
    d.nodo(170, 440, "chrome", "Sesiones de TikTok", "nunca salen de aquí")
    d.nodo(500, 250, "llave", "Usuario de IAM", "solo alcanza la agenda", SEGURIDAD)
    d.nodo(860, 250, "parametros", "Parameter Store", "cifrado con KMS", INTEGRACION)
    d.nodo(860, 450, "lambda", "AWS Lambda", "con su propio rol", COMPUTO)
    d.nodo(1440, 450, "mundo", "API de cada red", "permisos que puedes retirar")
    d.guardar("seguridad.svg")


if __name__ == "__main__":
    arquitectura()
    tiktok()
    seguridad()
