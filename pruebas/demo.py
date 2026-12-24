"""El panel con cuentas inventadas y AWS simulado. No publica nada ni necesita configuración.

    python -m pruebas.demo          y abre http://127.0.0.1:4341
"""
import io
import tempfile
from datetime import timedelta
from pathlib import Path

from agenda import modelo, servidor
from agenda.agenda import Agenda
from agenda.almacen import Almacen

from .test_panel import NubeFalsa

VIDEOS = Path(__file__).with_name("videos")
IMAGENES = Path(__file__).with_name("imagenes")
CUENTAS = {"Café Lumbre": "#b4552d", "Taller de Bici": "#2f6fb0", "Huerto en Casa": "#4f8a3c"}
# (cuenta, título, video o None si es un carrusel, días desde hoy, hora, cómo está)
PUBLICACIONES = [
    ("cafe-lumbre", "Tres errores al moler café", "moler", -5, 9, "publicada"),
    ("huerto-en-casa", "Albahaca que no se muere", "albahaca", -4, 12, "publicada"),
    ("taller-de-bici", "Cambia una cámara sin herramientas", "camara", -2, 19, "publicada"),
    ("cafe-lumbre", "Prensa francesa en un minuto", "prensa", -1, 18, "error"),
    ("taller-de-bici", "Cómo suena una cadena seca", "cadena", 1, 19, "programada"),
    ("huerto-en-casa", "Composta sin mal olor", "composta", 2, 12, "programada"),
    ("cafe-lumbre", "Tres métodos para tu café de la mañana", None, 3, 9, "programada"),
    ("cafe-lumbre", "Por qué tu espresso sale ácido", "espresso", 4, 9, "programada"),
    ("huerto-en-casa", "Qué sembrar en enero", "enero", 6, 12, "borrador"),
]


def preparar(carpeta):
    agenda = Agenda(Almacen(carpeta), NubeFalsa())
    for nombre, color in CUENTAS.items():
        cuenta = agenda.guardar_cuenta({"nombre": nombre, "color": color})
        for red in modelo.REDES:
            agenda._guardar_red(cuenta["id"], red, {}, cuenta["id"].replace("-", ""), f"{cuenta['id']}-{red}")
    for cuenta, titulo, video, dias, hora, como in PUBLICACIONES:
        local = modelo.ahora().astimezone().replace(hour=hora, minute=0, second=0) + timedelta(days=dias)
        cuando, tarde = modelo.a_texto(local), modelo.a_texto(local + timedelta(hours=2))
        if video:
            contenido = (VIDEOS / f"{video}.mp4").read_bytes()
            medio = {"video": {**agenda.almacen.recibir_video(io.BytesIO(contenido), len(contenido)), "nombre": f"{video}.mp4"}}
            segunda = "youtube"
        else:
            medio, segunda = {"imagenes": []}, "facebook"
            for ruta in sorted(IMAGENES.glob("*.jpg")):
                recibida = agenda.almacen.recibir_imagen(io.BytesIO(ruta.read_bytes()), ruta.stat().st_size)
                medio["imagenes"].append({**recibida, "nombre": ruta.name})
        p = agenda.guardar({
            "cuenta": cuenta, "titulo": titulo, "texto": f"{titulo}.\n\n#ejemplo",
            **medio,
            "redes": {"instagram": {"cuando": cuando}, "tiktok": {"cuando": cuando}, segunda: {"cuando": tarde}}})
        if como == "programada":
            agenda.agendar(p["id"])
        elif como != "borrador":
            for red in p["redes"]:
                if red == "tiktok":
                    agenda.almacen.poner_estado_tiktok(p["id"], {"estado": "publicada"})
                else:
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
