"""Las acciones del panel. Une el almacén local con la nube y cuida que nada salga dos veces."""
from datetime import timedelta

from . import conexiones, modelo, nube as nube_, tiktok
from .modelo import Invalido
from .navegador import SinNavegador

CORTADA = 16 * 60  # la función dura 15 minutos como máximo: pasado ese tiempo, «procesando» es que se cortó


class Agenda:
    def __init__(self, almacen, nube=None):
        self.almacen = almacen
        self.nube = nube
        self.google = conexiones.PermisosGoogle()
        self.avisar_reparto = lambda: None  # lo cambia Reparto cuando está en marcha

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
            hechos = self._con_tiktok(p["id"], estados)
            for red, destino in p["redes"].items():
                destino["estado"] = self._estado(destino, hechos.get(red))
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
        return self._con_tiktok(ident, self.nube.estados() if self.nube else {})

    def _con_tiktok(self, ident, estados):
        """Une lo que dejó escrito AWS con lo de TikTok, que se apunta en esta computadora."""
        propio = self.almacen.estados_tiktok().get(ident)
        return {**estados.get(ident, {}), **({"tiktok": propio} if propio else {})}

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
        if credencial is not None:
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

    def abrir_tiktok(self, ident):
        """Abre un Chrome aparte para que la persona inicie sesión. Su contraseña no pasa por aquí."""
        self._cuenta(ident)
        self._con_chrome(tiktok.abrir_sesion, ident)

    def conectar_tiktok(self, ident):
        self._cuenta(ident)
        usuario = self._con_chrome(tiktok.leer_sesion, ident)
        if not usuario:
            raise Invalido("Todavía no has iniciado sesión en esa ventana")
        self._guardar_red(ident, "tiktok", None, usuario, usuario.lower())

    def _con_chrome(self, accion, ident):
        try:
            return accion(self.almacen.perfil(ident))
        except SinNavegador as e:
            raise Invalido(str(e)) from None
        except ModuleNotFoundError:
            raise Invalido("Falta instalar una pieza: python -m pip install -r requirements.txt") from None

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
        if self.nube and red != "tiktok":
            self.nube.borrar_credencial(f"{ident}/{red}")
        cuenta["redes"].pop(red, None)
        self.almacen.guardar_cuenta(cuenta)

    def comprobar(self, ident):
        redes = [r for r in self._cuenta(ident)["redes"] if r != "tiktok"]
        resultado = self._nube().comprobar(ident, redes) if redes else {}
        if "tiktok" in self._cuenta(ident)["redes"]:
            usuario = self._con_chrome(tiktok.leer_sesion, ident)
            bien = usuario and usuario.lower() == self._cuenta(ident)["redes"]["tiktok"]["unico"]
            resultado["tiktok"] = "bien" if bien else "hay que volver a iniciar sesión"
        return resultado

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
        """Crea un aviso en AWS por cada red que falte. TikTok solo se marca: lo entrega `Reparto`."""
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
                minimo = modelo.ANTICIPACION_TIKTOK if red == "tiktok" else modelo.ANTICIPACION
                if modelo.a_fecha(p["redes"][red]["cuando"]) < modelo.ahora() + minimo:
                    raise Invalido(f"La hora de {nombre} ya pasó o está demasiado cerca")
            if faltan != ["tiktok"]:
                self._nube().subir_video(ident, self.almacen.ruta_video(p["video"]["archivo"]))
                self._nube().guardar_publicacion(p)
            for red in faltan:
                if red != "tiktok":
                    self._nube().cancelar(ident, red)  # por si quedó uno de un intento que se cortó
                    self._nube().programar(p, red)
                p["redes"][red]["programada"] = True
                self.almacen.guardar_publicacion(p)
        if "tiktok" in faltan:
            self.avisar_reparto()
        return p

    def _cancelar_pendientes(self, p, atendidas):
        for red, destino in p["redes"].items():
            if destino["programada"] and red not in atendidas:
                if red != "tiktok":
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
                    if red != "tiktok":
                        self.nube.cancelar(ident, red)
                self.nube.borrar_publicacion(p)
            self.almacen.poner_estado_tiktok(ident, None)
            self.almacen.borrar_publicacion(ident)

    def resolver(self, ident, red, accion):
        """Decide sobre una red con error o en duda: `publicada` la cierra y `reintentar` la vuelve a lanzar."""
        with self.almacen.candado:
            p = self.almacen.publicacion(ident)
            registro = self._atendidas(ident).get(red)
            estado = registro and self._estado(p["redes"][red], registro)["estado"]
            if estado not in ("error", "dudosa"):
                raise Invalido("Esa red no necesita revisión")
            if red == "tiktok":
                return self._resolver_tiktok(p, accion)
            nube = self._nube()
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

    def _resolver_tiktok(self, p, accion):
        if accion == "publicada":
            self.almacen.poner_estado_tiktok(p["id"], {"estado": "en_red"})
        elif accion == "reintentar":
            destino = p["redes"]["tiktok"]
            pronto = modelo.ahora() + modelo.ANTICIPACION_TIKTOK + timedelta(minutes=5)
            if modelo.a_fecha(destino["cuando"]) < pronto:  # si su hora sigue lejos, se respeta
                pronto = pronto.replace(minute=pronto.minute // 5 * 5, second=0)
                destino["cuando"] = modelo.a_texto(pronto)
            self.almacen.guardar_publicacion(p)
            self.almacen.poner_estado_tiktok(p["id"], None)
            self.avisar_reparto()
        else:
            raise Invalido("No conozco esa acción")
