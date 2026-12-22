"""Las acciones del panel. Une el almacén local con la nube y cuida que nada salga dos veces."""
from . import conexiones, modelo, nube as nube_
from .modelo import Invalido

CORTADA = 16 * 60  # la función dura 15 minutos como máximo: pasado ese tiempo, «procesando» es que se cortó


class Agenda:
    def __init__(self, almacen, nube=None):
        self.almacen = almacen
        self.nube = nube
        self.google = conexiones.PermisosGoogle()

    def _nube(self):
        if not self.nube:
            raise Invalido("Primero conecta AWS: sin eso no hay quién publique a la hora")
        return self.nube

    # ── Todo lo que pinta la pantalla ──
    def resumen(self):
        estados, aviso = {}, None
        if self.nube:
            try:
                estados = self.nube.estados()
            except Exception as e:  # sin internet el panel sigue sirviendo, pero lo dice
                aviso = f"No se pudo consultar AWS ({type(e).__name__}): lo que ves puede no estar al día."
        lista = []
        for p in self.almacen.publicaciones():
            for red, destino in p["redes"].items():
                destino["estado"] = self._estado(destino, estados.get(p["id"], {}).get(red))
            lista.append(p)
        return {"cuentas": list(self.almacen.cuentas().values()), "publicaciones": lista, "redes": modelo.REDES,
                "nube": bool(self.nube), "aviso": aviso}

    @staticmethod
    def _estado(destino, registro):
        """Lo que se enseña de una red: borrador, programada, atrasada o lo que diga la función."""
        if registro:
            cortada = (registro["estado"] in ("procesando", "publicando")
                       and modelo.ahora().timestamp() - registro["momento"] > CORTADA)
            if cortada:
                return {**registro, "estado": "dudosa", "error": "La función se cortó a medio camino"}
            return registro
        if not destino["programada"]:
            return {"estado": "borrador"}
        atraso = (modelo.ahora() - modelo.a_fecha(destino["cuando"])).total_seconds()
        return {"estado": "atrasada" if atraso > 10 * 60 else "programada"}

    def _atendidas(self, ident):
        return self.nube.estados().get(ident, {}) if self.nube else {}

    # ── Cuentas ──
    def guardar_cuenta(self, datos, ident=None):
        with self.almacen.candado:
            cuentas = self.almacen.cuentas()
            if ident and ident not in cuentas:
                raise Invalido("Esa cuenta no existe")
            cuenta = modelo.cuenta(datos, cuentas.get(ident))
            if not ident and cuenta["id"] in cuentas:
                raise Invalido("Ya tienes una cuenta con ese nombre")
            self.almacen.guardar_cuenta(cuenta)
        return cuenta

    def borrar_cuenta(self, ident):
        if any(p["cuenta"] == ident for p in self.almacen.publicaciones()):
            raise Invalido("Esa cuenta tiene publicaciones. Bórralas primero")
        for red in list(self._cuenta(ident)["redes"]):
            self.desconectar(ident, red)
        self.almacen.borrar_cuenta(ident)

    def _cuenta(self, ident):
        try:
            return self.almacen.cuentas()[ident]
        except KeyError:
            raise Invalido("Esa cuenta no existe") from None

    # ── Conectar redes ──
    def _guardar_red(self, ident, red, credencial, usuario, unico):
        """Guarda la credencial en AWS y apunta aquí solo el nombre público de la cuenta."""
        for otra in self.almacen.cuentas().values():
            if otra["id"] != ident and otra["redes"].get(red, {}).get("unico") == unico:
                raise Invalido(f"@{usuario} ya está conectada en «{otra['nombre']}». Elegiste la cuenta equivocada")
        self._nube().guardar_credencial(f"{ident}/{red}", credencial)
        with self.almacen.candado:
            cuenta = self._cuenta(ident)
            cuenta["redes"][red] = {"usuario": usuario, "unico": unico}
            self.almacen.guardar_cuenta(cuenta)

    def conectar_meta(self, ident, token, pagina_id):
        self._cuenta(ident)
        self._nube()
        pagina = next((p for p in conexiones.paginas_de_meta(token) if p["id"] == pagina_id), None)
        if not pagina:
            raise Invalido("Ese token no alcanza esa página")
        base = {"token": token, "pagina_id": pagina_id}
        self._guardar_red(ident, "facebook", base, pagina["nombre"], pagina_id)
        if pagina["instagram"]:
            self._guardar_red(ident, "instagram", {**base, "usuario": pagina["instagram"]},
                              pagina["instagram"], pagina["instagram"])
        return {"instagram": pagina["instagram"]}

    def conectar_tiktok(self, ident, clave, canal_id):
        self._cuenta(ident)
        self._nube()
        canal = next((c for c in conexiones.canales_de_tiktok(clave) if c["id"] == canal_id), None)
        if not canal:
            raise Invalido("Esa clave no alcanza ese TikTok")
        self._guardar_red(ident, "tiktok", {"clave": clave, "organizacion": canal["organizacion"],
                                            "canal_id": canal_id}, canal["usuario"], canal_id)

    def guardar_app_google(self, client_id, client_secret):
        if not client_id.endswith(".apps.googleusercontent.com") or not client_secret:
            raise Invalido("Revisa el ID de cliente y el secreto de Google")
        self._nube().guardar_credencial("_app/google", {"client_id": client_id, "client_secret": client_secret})

    def enlace_google(self, ident, regreso):
        self._cuenta(ident)
        app = self._nube().app_google()
        if not app:
            raise Invalido("Primero guarda los datos de tu app de Google")
        return self.google.enlace(app, ident, regreso)

    def terminar_google(self, estado, codigo, regreso):
        app = self._nube().app_google()
        ident, credencial, usuario = self.google.terminar(app, estado, codigo, regreso)
        self._guardar_red(ident, "youtube", credencial, usuario, credencial["canal_id"])

    def desconectar(self, ident, red):
        cuenta = self._cuenta(ident)
        if any(p["cuenta"] == ident and p["redes"].get(red, {}).get("programada")
               and red not in self._atendidas(p["id"]) for p in self.almacen.publicaciones()):
            raise Invalido("Hay publicaciones programadas en esa red. Cancélalas primero")
        if self.nube:
            self.nube.borrar_credencial(f"{ident}/{red}")
        cuenta["redes"].pop(red, None)
        self.almacen.guardar_cuenta(cuenta)

    def comprobar(self, ident):
        redes = list(self._cuenta(ident)["redes"])
        return self._nube().comprobar(ident, redes) if redes else {}

    # ── Publicaciones ──
    def guardar(self, datos, ident=None):
        """Guarda como borrador. Si ya estaba programada, antes cancela lo que no ha salido."""
        with self.almacen.candado:
            anterior = self.almacen.publicacion(ident) if ident else None
            nueva = modelo.publicacion(datos, self.almacen.cuentas(), anterior)
            if not self.almacen.ruta_video(nueva["video"]["archivo"]).exists():
                raise Invalido("Falta el video")
            if anterior:
                atendidas = self._atendidas(ident)
                if atendidas and (nueva["cuenta"] != anterior["cuenta"]
                                  or nueva["video"]["archivo"] != anterior["video"]["archivo"]):
                    raise Invalido("Ya salió en alguna red: no se puede cambiar de cuenta ni de video. Haz una nueva")
                self._cancelar_pendientes(anterior, atendidas)
                for red in atendidas:  # lo que ya pasó no se reescribe
                    nueva["redes"][red] = anterior["redes"][red]
            self.almacen.guardar_publicacion(nueva)
        return nueva

    def agendar(self, ident):
        """Sube el video y crea un aviso por cada red que falte."""
        nube = self._nube()
        with self.almacen.candado:
            p = self.almacen.publicacion(ident)
            conectadas = self._cuenta(p["cuenta"])["redes"]
            atendidas = self._atendidas(ident)
            faltan = [r for r, d in p["redes"].items() if not d["programada"] and r not in atendidas]
            if not faltan:
                raise Invalido("No queda nada por agendar en esta publicación")
            for red in faltan:
                nombre = modelo.REDES[red]["nombre"]
                if red not in conectadas:
                    raise Invalido(f"{nombre} no está conectado en esta cuenta")
                if modelo.a_fecha(p["redes"][red]["cuando"]) < modelo.ahora() + modelo.ANTICIPACION:
                    raise Invalido(f"La hora de {nombre} ya pasó o está demasiado cerca")
            nube.subir_video(ident, self.almacen.ruta_video(p["video"]["archivo"]))
            nube.guardar_publicacion(p)
            for red in faltan:
                nube.cancelar(ident, red)  # por si quedó uno de un intento que se cortó
                nube.programar(p, red)
                p["redes"][red]["programada"] = True
                self.almacen.guardar_publicacion(p)
        return p

    def _cancelar_pendientes(self, p, atendidas):
        for red, destino in p["redes"].items():
            if destino["programada"] and red not in atendidas:
                self._nube().cancelar(p["id"], red)
                destino["programada"] = False
        self.almacen.guardar_publicacion(p)

    def cancelar(self, ident):
        with self.almacen.candado:
            p = self.almacen.publicacion(ident)
            self._cancelar_pendientes(p, self._atendidas(ident))
        return p

    def borrar(self, ident):
        """La quita del panel y de AWS. Lo que ya se publicó sigue en la red."""
        with self.almacen.candado:
            p = self.almacen.publicacion(ident)
            if any(e["estado"] in ("procesando", "publicando") for e in self._atendidas(ident).values()):
                raise Invalido("Se está publicando ahora mismo. Espera a que termine")
            if self.nube:
                for red in p["redes"]:
                    self.nube.cancelar(ident, red)
                self.nube.borrar_publicacion(p)
            self.almacen.borrar_publicacion(ident)

    def resolver(self, ident, red, accion):
        """Decide sobre una red con error o en duda: `publicada` la cierra y `reintentar` la vuelve a lanzar."""
        nube = self._nube()
        with self.almacen.candado:
            p = self.almacen.publicacion(ident)
            registro = self._atendidas(ident).get(red)
            estado = registro and self._estado(p["redes"][red], registro)["estado"]
            if estado not in ("error", "dudosa"):
                raise Invalido("Esa red no necesita revisión")
            if accion == "publicada":
                nube.poner_estado(ident, red, {"estado": "publicada", "id": None, "enlace": None,
                                               "momento": int(modelo.ahora().timestamp())})
            elif accion == "reintentar":
                p["redes"][red].update(cuando=nube_.en_un_minuto(modelo.ahora()), programada=False)
                nube.subir_video(ident, self.almacen.ruta_video(p["video"]["archivo"]))
                nube.guardar_publicacion(p)
                nube.cancelar(ident, red)
                nube.borrar_estado(ident, red)
                nube.programar(p, red)
                p["redes"][red]["programada"] = True
                self.almacen.guardar_publicacion(p)
            else:
                raise Invalido("No conozco esa acción")
