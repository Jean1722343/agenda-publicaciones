"""Punto de entrada.

    python -m agenda                                abre el panel
    python -m agenda conectar-aws agenda-aws.json   conecta el panel con tu AWS
    python -m agenda celular                        pasa los videos de TikTok a la app del celular
    python -m agenda importar CARPETA --cuenta ID   mete varios videos de golpe, uno por día
"""
import argparse
import json
import os
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path

from . import nube, servidor
from .agenda import Agenda
from .almacen import Almacen
from .celular import Celular
from .modelo import REDES, Invalido, a_texto

DATOS = Path(os.environ.get("AGENDA_DATOS", Path(__file__).parent.parent / "datos"))


def abrir_panel(args):
    agenda = Agenda(Almacen(DATOS), nube.abrir(DATOS))
    try:
        web = servidor.crear(agenda, args.puerto)
    except OSError:
        raise Invalido(f"El puerto {args.puerto} está ocupado. ¿Ya tienes el panel abierto? Prueba con --puerto 4341")
    celular = Celular(agenda.almacen, agenda.nube)
    agenda.avisar_celular = celular.despertar.set
    celular.arrancar()
    direccion = f"http://127.0.0.1:{args.puerto}"
    print(f"Panel en {direccion}  (Ctrl + C para cerrarlo; lo programado sale igual)")
    if not args.sin_navegador:
        webbrowser.open(direccion)
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        pass


def conectar(args):
    nube.conectar_aws(args.archivo, DATOS)
    Path(args.archivo).unlink()
    print("AWS conectado. Borré el archivo de la llave; quedó en ~/.aws/credentials. Reinicia el panel.")


def pasar_al_celular(args):
    celular = Celular(Almacen(DATOS), nube.abrir(DATOS))
    pasados = celular.pasada_cable()
    if pasados is None and not celular.nube:
        raise Invalido("No encuentro un celular con la app. Conéctalo por USB, con la depuración USB encendida")
    subidos = celular.pasada_nube()
    print(f"{pasados or 0} videos por el cable y {subidos} por AWS. Abre la app para verlos")


def importar(args):
    """Crea un borrador por cada `nombre.mp4` que tenga su `nombre.json` con `titulo` y `texto`."""
    agenda = Agenda(Almacen(DATOS))
    cuenta = agenda.almacen.cuentas().get(args.cuenta)
    if not cuenta:
        raise Invalido(f"No existe la cuenta «{args.cuenta}». Créala primero en el panel")
    dia = datetime.strptime(f"{args.desde} {args.hora}", "%Y-%m-%d %H:%M")
    creados = 0
    for video in sorted(Path(args.carpeta).glob("*.mp4")):
        ficha = video.with_suffix(".json")
        if not ficha.exists():
            print(f"  {video.name}: sin su .json, la salto")
            continue
        datos = json.loads(ficha.read_text(encoding="utf-8"))
        with video.open("rb") as f:
            recibido = agenda.almacen.recibir_video(f, video.stat().st_size)
        cuando = a_texto((dia + timedelta(days=creados)).astimezone())  # la hora local de esta computadora
        agenda.guardar({"cuenta": args.cuenta, "titulo": datos["titulo"], "texto": datos["texto"],
                        "video": {**recibido, "nombre": video.name}, "ia": cuenta["ia"],
                        "ninos": cuenta["ninos"],
                        "redes": {red: {"cuando": cuando} for red in args.redes.split(",")}})
        creados += 1
    print(f"{creados} borradores creados. Revísalos y agéndalos en el panel.")


def main():
    p = argparse.ArgumentParser(prog="agenda", description="Agenda videos en varias cuentas y redes.")
    p.add_argument("--puerto", type=int, default=4340)
    p.add_argument("--sin-navegador", action="store_true")
    p.set_defaults(accion=abrir_panel)
    sub = p.add_subparsers()
    c = sub.add_parser("conectar-aws", help="conecta el panel con tu AWS")
    c.add_argument("archivo")
    c.set_defaults(accion=conectar)
    c = sub.add_parser("celular", help="pasa los videos de TikTok a la app del celular")
    c.set_defaults(accion=pasar_al_celular)
    i = sub.add_parser("importar", help="crea un borrador por cada video de una carpeta")
    i.add_argument("carpeta")
    i.add_argument("--cuenta", required=True)
    i.add_argument("--desde", required=True, help="primer día, AAAA-MM-DD")
    i.add_argument("--hora", default="19:00")
    i.add_argument("--redes", default=",".join(REDES))
    i.set_defaults(accion=importar)
    args = p.parse_args()
    try:
        args.accion(args)
    except (Invalido, FileNotFoundError) as e:
        raise SystemExit(f"Error: {e}")
    except ModuleNotFoundError as e:
        raise SystemExit(f"Falta instalar {e.name}. Corre: python -m pip install -r requirements.txt")


if __name__ == "__main__":
    main()
