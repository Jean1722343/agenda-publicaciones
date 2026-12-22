"""El panel con cuentas inventadas y AWS simulado. No publica nada ni necesita configuración.

    python -m pruebas.demo          y abre http://127.0.0.1:4341
"""
import io
import tempfile
from datetime import timedelta

from agenda import modelo, servidor
from agenda.agenda import Agenda
from agenda.almacen import Almacen

from .test_panel import MP4, NubeFalsa

CUENTAS = {"Café Lumbre": "#b4552d", "Taller de Bici": "#2f6fb0", "Huerto en Casa": "#4f8a3c"}
# (cuenta, título, días desde hoy, hora, cómo está)
PUBLICACIONES = [
    ("cafe-lumbre", "Tres errores al moler café", -5, 9, "publicada"),
    ("huerto-en-casa", "Albahaca que no se muere", -4, 12, "publicada"),
    ("taller-de-bici", "Cambia una cámara sin herramientas", -2, 19, "publicada"),
    ("cafe-lumbre", "Prensa francesa en un minuto", -1, 18, "error"),
    ("taller-de-bici", "Cómo suena una cadena seca", 1, 19, "programada"),
    ("huerto-en-casa", "Composta sin mal olor", 2, 12, "programada"),
    ("cafe-lumbre", "Por qué tu espresso sale ácido", 4, 9, "programada"),
    ("huerto-en-casa", "Qué sembrar en enero", 6, 12, "borrador"),
]


def preparar(carpeta):
    agenda = Agenda(Almacen(carpeta), NubeFalsa())
    for nombre, color in CUENTAS.items():
        cuenta = agenda.guardar_cuenta({"nombre": nombre, "color": color})
        for red in modelo.REDES:
            agenda._guardar_red(cuenta["id"], red, {}, cuenta["id"].replace("-", ""), f"{cuenta['id']}-{red}")
    for cuenta, titulo, dias, hora, como in PUBLICACIONES:
        local = modelo.ahora().astimezone().replace(hour=hora, minute=0, second=0) + timedelta(days=dias)
        cuando, tarde = modelo.a_texto(local), modelo.a_texto(local + timedelta(hours=2))
        p = agenda.guardar({
            "cuenta": cuenta, "titulo": titulo, "texto": f"{titulo}.\n\n#ejemplo",
            "video": {**agenda.almacen.recibir_video(io.BytesIO(MP4), len(MP4)), "nombre": "ejemplo.mp4"},
            "redes": {"instagram": {"cuando": cuando}, "tiktok": {"cuando": cuando}, "youtube": {"cuando": tarde}}})
        if como == "programada":
            agenda.agendar(p["id"])
        elif como != "borrador":
            for red in p["redes"]:
                agenda.nube.poner_estado(p["id"], red, {"estado": "publicada", "momento": 0})
        if como == "error":
            agenda.nube.poner_estado(p["id"], "instagram", {
                "estado": "error", "momento": 0, "error": "El permiso de esta cuenta caducó. Vuelve a conectarla"})
    return agenda


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as carpeta:
        print("Demo en http://127.0.0.1:4341  (Ctrl + C para cerrarla)")
        try:
            servidor.crear(preparar(carpeta), 4341).serve_forever()
        except KeyboardInterrupt:
            pass
