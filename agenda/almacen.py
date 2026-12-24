"""Lo que vive en esta computadora: cuentas, publicaciones, videos e imágenes, en archivos JSON dentro de `datos/`.

Aquí **no hay credenciales**. Las de las redes van cifradas a AWS y las de AWS a `~/.aws/credentials`.
"""
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

from . import modelo
from .modelo import IMAGEN, VIDEO, Invalido


def medir(ruta):
    """El ancho y el alto de un JPEG, que están en su cabecera."""
    with ruta.open("rb") as f:
        if f.read(2) != b"\xff\xd8":
            raise Invalido("Ese archivo no es una imagen JPG")
        while True:
            marca = f.read(1)
            while marca and marca != b"\xff":  # entre bloques puede haber relleno
                marca = f.read(1)
            while marca == b"\xff":
                marca = f.read(1)
            if not marca or marca == b"\xda":  # llegaron los pixeles sin decir la medida
                raise Invalido("Esa imagen está dañada")
            bloque = f.read(2)
            if marca[0] in range(0xC0, 0xD0) and marca[0] not in (0xC4, 0xC8, 0xCC):
                medida = f.read(5)
                alto, ancho = int.from_bytes(medida[1:3], "big"), int.from_bytes(medida[3:5], "big")
                if not alto or not ancho:
                    raise Invalido("Esa imagen está dañada")
                return ancho, alto
            f.seek(max(int.from_bytes(bloque, "big") - 2, 0), 1)


class Almacen:
    def __init__(self, carpeta):
        self.carpeta = Path(carpeta)
        self.videos = self.carpeta / "videos"
        self.imagenes = self.carpeta / "imagenes"
        self.publicaciones_dir = self.carpeta / "publicaciones"
        for c in (self.videos, self.imagenes, self.publicaciones_dir):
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
            suyos = modelo.archivos(self.publicacion(ident))
            self._ruta(ident).unlink()
            self.soltar(suyos)

    def soltar(self, nombres):
        """Borra los archivos que ya no usa ninguna publicación."""
        with self.candado:
            en_uso = {a for p in self.publicaciones() for a in modelo.archivos(p)}
            for archivo in nombres:
                if archivo not in en_uso:
                    self.ruta(archivo).unlink(missing_ok=True)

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

    # ── Videos e imágenes ──
    def ruta(self, archivo):
        if not re.fullmatch(r"[a-z0-9-]+\.(mp4|jpg)", archivo):
            raise Invalido("Ese archivo no existe")
        return (self.videos if archivo.endswith(".mp4") else self.imagenes) / archivo

    def recibir_video(self, flujo, total):
        if not 0 < total <= VIDEO:
            raise Invalido("El video debe pesar entre 1 byte y 1 GB")

        def revisar(ruta):
            with ruta.open("rb") as f:
                if f.read(12)[4:8] != b"ftyp":
                    raise Invalido("Ese archivo no es un MP4")
        return self._recibir(flujo, total, f"v-{secrets.token_hex(8)}.mp4", revisar)

    def recibir_imagen(self, flujo, total):
        if not 0 < total <= IMAGEN:
            raise Invalido("Cada imagen puede pesar hasta 8 MB")
        archivo = f"i-{secrets.token_hex(8)}.jpg"
        recibida = self._recibir(flujo, total, archivo, medir)
        ancho, alto = medir(self.ruta(archivo))
        return {**recibida, "ancho": ancho, "alto": alto}

    def _recibir(self, flujo, total, archivo, revisar):
        """Guarda un archivo leyendo por partes, sin cargarlo entero en memoria."""
        destino_final = self.ruta(archivo)
        temporal = destino_final.with_name(f"{archivo}.parte")
        try:
            with temporal.open("wb") as destino:
                faltan = total
                while faltan:
                    trozo = flujo.read(min(faltan, 1024 * 1024))
                    if not trozo:
                        raise Invalido("La subida se cortó")
                    destino.write(trozo)
                    faltan -= len(trozo)
            revisar(temporal)
            os.replace(temporal, destino_final)
        finally:
            temporal.unlink(missing_ok=True)
        return {"archivo": archivo, "bytes": total}
