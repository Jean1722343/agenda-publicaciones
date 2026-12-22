"""Lleva a TikTok Studio lo que ya entró en los diez días que TikTok deja programar.

Corre dentro del panel mientras está abierto. Con `python -m agenda tiktok` hace una sola pasada, que es lo
que usa la tarea de Windows para no depender de que abras el panel.
"""
import socket
import threading

from . import modelo, tiktok

CERROJO = 4339   # puerto que solo puede tener un proceso: evita que el panel y la tarea suban lo mismo a la vez
INTENTOS = 2


class Reparto:
    def __init__(self, agenda):
        self.agenda = agenda
        self.almacen = agenda.almacen
        self.despertar = threading.Event()

    def arrancar(self):
        self.agenda.avisar_reparto = self.despertar.set
        threading.Thread(target=self._siempre, daemon=True).start()

    def _siempre(self):
        while True:
            try:
                self.pasada()
            except Exception as e:  # una pasada mala no apaga las siguientes
                print(f"Reparto de TikTok: {type(e).__name__}")
            self.despertar.wait(60)
            self.despertar.clear()

    def pendientes(self):
        """Lo agendado en TikTok que ya se puede entregar, primero lo más cercano."""
        ahora, hechos = modelo.ahora(), self.almacen.estados_tiktok()
        listos = []
        for p in self.almacen.publicaciones():
            destino = p["redes"].get("tiktok")
            if destino and destino["programada"] and p["id"] not in hechos:
                falta = modelo.a_fecha(destino["cuando"]) - ahora
                if modelo.ANTICIPACION_TIKTOK_MINIMA <= falta <= tiktok.VENTANA:
                    listos.append(p)
        return sorted(listos, key=lambda p: p["redes"]["tiktok"]["cuando"])

    def pasada(self):
        if not self.pendientes():
            return 0
        with socket.socket() as cerrojo:
            try:
                cerrojo.bind(("127.0.0.1", CERROJO))
            except OSError:
                return 0  # otro proceso ya está en eso
            hechas = 0
            for p in self.pendientes():
                hechas += self._entregar(p["id"])
            return hechas

    def _entregar(self, ident):
        with self.almacen.candado:  # desde aquí el panel ya no deja editarla ni cancelarla
            p = self.almacen.publicacion(ident)
            destino = p["redes"].get("tiktok")
            if not destino or not destino["programada"] or ident in self.almacen.estados_tiktok():
                return False
            self.almacen.poner_estado_tiktok(ident, {"estado": "procesando"})
        sesion = self.almacen.cuentas().get(p["cuenta"], {}).get("redes", {}).get("tiktok")
        resultado = {"estado": "error", "error": "TikTok ya no está conectado en esta cuenta"}
        for intento in range(INTENTOS if sesion else 0):
            try:
                tiktok.programar(
                    self.almacen.perfil(p["cuenta"]), sesion["usuario"],
                    self.almacen.ruta_video(p["video"]["archivo"]), destino["texto"] or p["texto"],
                    modelo.a_fecha(destino["cuando"]).astimezone(), p.get("ia_tiktok", p["ia"]),
                    lambda: self.almacen.poner_estado_tiktok(ident, {"estado": "publicando"}),
                    self.almacen.carpeta / "capturas" / f"{ident}.png")
                resultado = {"estado": "en_red"}
                break
            except tiktok.Dudoso as e:
                resultado = {"estado": "dudosa", "error": str(e)}
                break
            except tiktok.NoSeProgramo as e:
                resultado = {"estado": "error", "error": str(e)}
                if isinstance(e, tiktok.HaceFaltaPersona):
                    break
        self.almacen.poner_estado_tiktok(ident, resultado)
        return resultado["estado"] == "en_red"
