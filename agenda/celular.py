"""Le pasa los videos e imágenes de TikTok a la app del celular, y apunta aquí los que ya se publicaron.

Van por dos caminos, y los dos dejan la misma lista:

- **AWS**: cada archivo espera en `celular/` de la cubeta hasta que el celular avisa que ya lo tiene, y ahí se
  borra. La app no tiene llaves de AWS: usa enlaces firmados que duran siete días y se renuevan con cada lista.
- **El cable USB**, con `adb`. Empareja la app la primera vez y sirve aunque no haya AWS.
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import modelo
from .modelo import Invalido

APP = "app.agenda.celular"
CARPETA = f"/sdcard/Android/data/{APP}/files"
CADA = 30                  # segundos entre miradas al cable
CADA_NUBE = 5 * 60         # y a AWS: cada mirada es una lectura de S3
RENOVAR = 20 * 3600        # los enlaces duran siete días; se renuevan a diario


def _adb():
    encontrado = shutil.which("adb")
    if encontrado:
        return encontrado
    for base in (os.environ.get("ANDROID_HOME"), Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk"):
        ruta = Path(base or "") / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
        if ruta.is_file():
            return str(ruta)
    return None


class Celular:
    def __init__(self, almacen, nube=None, adb=None):
        self.almacen = almacen
        self.nube = nube
        self.adb = adb or _adb()
        self.serie = None
        self.por_cable = None  # lo último que se dejó por USB: (celular, lista, momento)
        self.despertar = threading.Event()

    # ── Qué hay que pasar y qué contesta el celular ──
    @staticmethod
    def _archivos(pieza):
        return [i["archivo"] for i in pieza.get("imagenes", [pieza])]

    def _piezas(self):
        hechas, cuentas = self.almacen.estados_tiktok(), self.almacen.cuentas()
        piezas = []
        for p in self.almacen.publicaciones():
            destino = p["redes"].get("tiktok")
            if destino and destino["programada"] and p["id"] not in hechas:
                archivos = [{"archivo": m["archivo"], "bytes": self.almacen.ruta(m["archivo"]).stat().st_size}
                            for m in modelo.medios(p, "tiktok")]
                cuenta = cuentas.get(p["cuenta"], {})
                piezas.append({"id": p["id"], "titulo": p["titulo"], "texto": destino["texto"] or p["texto"],
                               "cuenta": cuenta.get("nombre", ""), "color": cuenta.get("color", ""),
                               "usuario": cuenta.get("redes", {}).get("tiktok", {}).get("usuario", ""),
                               **archivos[0], **({"imagenes": archivos} if p.get("imagenes") else {}),
                               "cuando": int(modelo.a_fecha(destino["cuando"]).timestamp() * 1000)})
        return piezas

    def _atender(self, texto):
        """El reporte del celular: qué archivos tiene y qué publicó la persona. Uno viejo no cuenta."""
        try:
            reporte = json.loads(texto)
            momento, tengo, publicados = int(reporte["momento"]), list(reporte["tengo"]), dict(reporte["publicados"])
        except (TypeError, ValueError, KeyError):
            return
        with self.almacen.candado:
            celular = self.almacen.celular()
            if momento <= celular.get("momento", 0):
                return
            self.almacen.guardar_celular({**celular, "momento": momento, "tengo": tengo})
            hechas = self.almacen.estados_tiktok()
            suyas = {p["id"] for p in self.almacen.publicaciones() if p["redes"].get("tiktok", {}).get("programada")}
            for ident in suyas & set(publicados):
                if publicados[ident] and ident not in hechas:
                    self.almacen.poner_estado_tiktok(ident, {"estado": "publicada", "id": None, "enlace": None})
                elif not publicados[ident] and ident in hechas:  # la marcó por error y la devolvió a pendientes
                    self.almacen.poner_estado_tiktok(ident, None)

    # ── Por AWS ──
    def pasada_nube(self):
        """Devuelve cuántos archivos subió. Solo sube los que el celular no tiene, y borra los que ya recibió."""
        if not self.nube:
            return 0
        self._atender(self.nube.leer_buzon())
        piezas, celular = self._piezas(), self.almacen.celular()
        faltan = sorted({a for p in piezas for a in self._archivos(p)} - set(celular.get("tengo", [])))
        lista = json.dumps([piezas, faltan], ensure_ascii=False)
        escrito = celular.get("escrito", {})
        if escrito.get("lista") == lista and time.time() - escrito.get("momento", 0) < RENOVAR:
            return 0
        subidos = sum(self.nube.subir_al_buzon(self.almacen.ruta(a)) for a in faltan)
        self.nube.escribir_buzon(piezas, set(faltan))
        with self.almacen.candado:
            self.almacen.guardar_celular({**self.almacen.celular(), "escrito": {"lista": lista, "momento": int(time.time())}})
        return subidos

    # ── Por USB ──
    def _correr(self, *orden, limite=20):
        r = subprocess.run([self.adb, *(("-s", self.serie) if self.serie else ()), *orden], capture_output=True,
                           timeout=limite, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode, r.stdout.decode("utf-8", "replace")

    def buscar(self):
        """El primer celular conectado que tenga la app. Los que no han dado permiso no cuentan."""
        self.serie = None
        if not self.adb:
            return False
        lineas = self._correr("devices")[1].splitlines()[1:]
        for serie in [linea.split("\t")[0] for linea in lineas if linea.strip().endswith("\tdevice")]:
            self.serie = serie
            if APP in self._correr("shell", "pm", "path", APP)[1]:
                return True
        self.serie = None
        return False

    def pasada_cable(self):
        """Devuelve cuántos archivos pasó, o None si no hay celular."""
        if not self.buscar():
            return None
        codigo, texto = self._correr("shell", "cat", f"{CARPETA}/reporte.json")
        self._atender(texto if codigo == 0 else None)
        piezas = self._piezas()
        lista = json.dumps(piezas, ensure_ascii=False)
        antes = self.por_cable
        if antes and antes[:2] == (self.serie, lista) and time.time() - antes[2] < RENOVAR:
            return 0
        archivos = {a for p in piezas for a in self._archivos(p)}
        pasados = sum([self._pasar(self.almacen.ruta(a)) for a in sorted(archivos)])
        with self.almacen.candado:  # ya están todos allá: que no suban también a AWS
            celular = self.almacen.celular()
            tengo = sorted({*celular.get("tengo", []), *archivos})
            if tengo != celular.get("tengo"):
                self.almacen.guardar_celular({**celular, "tengo": tengo})
        with tempfile.TemporaryDirectory() as t:
            entrada = Path(t) / "entrada.json"
            entrada.write_text(json.dumps({"hecha": int(time.time() * 1000), **(self.nube.enlaces_buzon() if self.nube else {}), "piezas": piezas},
                                          ensure_ascii=False), encoding="utf-8")
            self._subir(entrada)  # al final: así nunca nombra un archivo que no llegó
        self.por_cable = (self.serie, lista, time.time())
        return pasados

    def _pasar(self, ruta):
        if self._correr("shell", "stat", "-c", "%s", f"{CARPETA}/{ruta.name}")[1].strip() == str(ruta.stat().st_size):
            return False
        self._subir(ruta)
        return True

    def _subir(self, ruta):
        """Con otro nombre y luego se renombra: la app nunca ve un archivo a medias."""
        parte = f"{CARPETA}/{ruta.name}.parte"
        if (self._correr("push", str(ruta), parte, limite=300)[0]
                or self._correr("shell", "mv", parte, f"{CARPETA}/{ruta.name}")[0]):
            raise Invalido("Se cortó el paso al celular. Revisa el cable y abre la app una vez")

    # ── Dentro del panel ──
    def arrancar(self):
        threading.Thread(target=self._siempre, daemon=True).start()

    def _siempre(self):
        toca_nube = 0
        while True:
            avisado = self.despertar.wait(CADA)
            self.despertar.clear()
            tareas = [self.pasada_cable]
            if avisado or time.time() >= toca_nube:
                tareas.append(self.pasada_nube)
                toca_nube = time.time() + CADA_NUBE
            for tarea in tareas:
                try:
                    tarea()
                except Exception as e:  # sin internet o sin cable a medio camino es normal: se repite después
                    print(f"Celular: {type(e).__name__}")
