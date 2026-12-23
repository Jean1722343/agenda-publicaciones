"""Lo que vive en esta computadora: cuentas, publicaciones y videos, en archivos JSON dentro de `datos/`.

Aquí **no hay credenciales**. Las de las redes van cifradas a AWS y las de AWS a `~/.aws/credentials`.
"""
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

from .modelo import VIDEO, Invalido


class Almacen:
    def __init__(self, carpeta):
        self.carpeta = Path(carpeta)
        self.videos = self.carpeta / "videos"
        self.publicaciones_dir = self.carpeta / "publicaciones"
        for c in (self.videos, self.publicaciones_dir):
            c.mkdir(parents=True, exist_ok=True)
        self.candado = threading.RLock()  # el servidor atiende varias peticiones a la vez

    # ── JSON ──
    @staticmethod
    def _leer(ruta, defecto):
        try:
            return json.loads(ruta.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return defecto

    @staticmethod
    def _escribir(ruta, datos):
        """Escribe en un archivo temporal y lo renombra, para no dejar nunca un JSON a medias."""
        temporal = ruta.with_suffix(f".{secrets.token_hex(4)}.tmp")
        temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporal, ruta)

    # ── Cuentas ──
    def cuentas(self):
        return self._leer(self.carpeta / "cuentas.json", {})

    def guardar_cuenta(self, cuenta):
        with self.candado:
            todas = self.cuentas()
            todas[cuenta["id"]] = cuenta
            self._escribir(self.carpeta / "cuentas.json", todas)

    def borrar_cuenta(self, ident):
        with self.candado:
            todas = self.cuentas()
            todas.pop(ident, None)
            self._escribir(self.carpeta / "cuentas.json", todas)

    # ── Publicaciones ──
    def _ruta(self, ident):
        if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}", ident):
            raise Invalido("Esa publicación no existe")
        return self.publicaciones_dir / f"{ident}.json"

    def publicacion(self, ident):
        datos = self._leer(self._ruta(ident), None)
        if datos is None:
            raise Invalido("Esa publicación no existe")
        return datos

    def publicaciones(self):
        leidas = (self._leer(r, None) for r in sorted(self.publicaciones_dir.glob("*.json")))
        return [p for p in leidas if p]  # una puede borrarse mientras se lee la lista

    def guardar_publicacion(self, publicacion):
        with self.candado:
            self._escribir(self._ruta(publicacion["id"]), publicacion)

    def borrar_publicacion(self, ident):
        with self.candado:
            archivo = self.publicacion(ident)["video"]["archivo"]
            self._ruta(ident).unlink()
            if not any(p["video"]["archivo"] == archivo for p in self.publicaciones()):
                self.ruta_video(archivo).unlink(missing_ok=True)

    # ── TikTok ──
    # Lo publica la persona desde su celular, así que su estado vive aquí y no en AWS.
    def estados_tiktok(self):
        return self._leer(self.carpeta / "tiktok.json", {})

    def poner_estado_tiktok(self, ident, estado):
        """Con `estado` en None lo olvida."""
        with self.candado:
            todos = self.estados_tiktok()
            todos.pop(ident, None)
            if estado:
                todos[ident] = {**estado, "momento": int(time.time())}
            self._escribir(self.carpeta / "tiktok.json", todos)

    def celular(self):
        """Lo último que contó la app del celular y lo último que se le dejó en AWS."""
        return self._leer(self.carpeta / "celular.json", {})

    def guardar_celular(self, datos):
        with self.candado:
            self._escribir(self.carpeta / "celular.json", datos)

    # ── Videos ──
    def ruta_video(self, archivo):
        if not re.fullmatch(r"[a-z0-9-]+\.mp4", archivo):
            raise Invalido("Ese video no existe")
        return self.videos / archivo

    def recibir_video(self, flujo, total):
        """Guarda un MP4 leyendo por partes, sin cargarlo entero en memoria."""
        if not 0 < total <= VIDEO:
            raise Invalido("El video debe pesar entre 1 byte y 1 GB")
        archivo = f"v-{secrets.token_hex(8)}.mp4"
        temporal = self.videos / f"{archivo}.parte"
        try:
            with temporal.open("wb") as destino:
                faltan = total
                while faltan:
                    trozo = flujo.read(min(faltan, 1024 * 1024))
                    if not trozo:
                        raise Invalido("La subida se cortó")
                    destino.write(trozo)
                    faltan -= len(trozo)
            with temporal.open("rb") as f:
                if f.read(12)[4:8] != b"ftyp":
                    raise Invalido("Ese archivo no es un MP4")
            os.replace(temporal, self.videos / archivo)
        finally:
            temporal.unlink(missing_ok=True)
        return {"archivo": archivo, "bytes": total}
