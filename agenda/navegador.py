"""Maneja un Chrome de verdad por su protocolo DevTools.

Cada cuenta tiene su propio perfil de Chrome dentro de `datos/navegador/`: ahí vive la sesión que tú
iniciaste, separada de tu Chrome de siempre y de las demás cuentas.
"""
import base64
import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

CHROMES = [
    os.environ.get("CHROME_PATH"),
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome"),
    shutil.which("chromium"),
]


class SinNavegador(Exception):
    """Chrome no está, no abrió o dejó de contestar."""


def ruta_chrome():
    ruta = next((c for c in CHROMES if c and Path(c).exists()), None)
    if not ruta:
        raise SinNavegador("No encontré Google Chrome. Instálalo o pon su ruta en la variable CHROME_PATH")
    return ruta


def abrir_normal(perfil, direccion):
    """Abre un Chrome común, sin control desde fuera, para que la persona inicie sesión.

    Google rechaza el inicio de sesión en un Chrome controlado por un programa.
    """
    perfil = Path(perfil)
    perfil.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([ruta_chrome(), f"--user-data-dir={perfil.resolve()}", "--no-first-run",
                      "--no-default-browser-check", direccion], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Navegador:
    """Una pestaña de Chrome con el perfil de una cuenta. Si ese Chrome ya estaba abierto, se conecta a él."""

    def __init__(self, perfil, direccion="about:blank"):
        from websockets.sync.client import connect  # solo hace falta si se usa TikTok
        self.perfil = Path(perfil)
        self.perfil.mkdir(parents=True, exist_ok=True)
        self.propio = not self._puerto()
        if self.propio:
            self._lanzar()
        puerto = self._puerto()
        pedido = urllib.request.Request(f"http://127.0.0.1:{puerto}/json/new?about:blank", method="PUT")
        try:
            with urllib.request.urlopen(pedido, timeout=10) as r:
                pestana = json.load(r)
            self.ws = connect(pestana["webSocketDebuggerUrl"], max_size=None)
        except OSError:
            raise SinNavegador("No se pudo hablar con Chrome. Cierra sus ventanas y vuelve a intentarlo") from None
        self.numero = 0
        self.cdp("Page.enable")
        self.ir(direccion)

    def _puerto(self):
        """El puerto de un Chrome vivo con este perfil, o None. Chrome lo apunta en un archivo."""
        try:
            puerto = int((self.perfil / "DevToolsActivePort").read_text().split()[0])
            urllib.request.urlopen(f"http://127.0.0.1:{puerto}/json/version", timeout=2).close()
            return puerto
        except (OSError, ValueError, IndexError):
            return None

    def _lanzar(self):
        if (self.perfil / "lockfile").exists():  # en Windows existe mientras ese Chrome está abierto
            raise SinNavegador("Cierra primero la ventana de Chrome de esa cuenta")
        (self.perfil / "DevToolsActivePort").unlink(missing_ok=True)
        opciones = ["--remote-debugging-port=0", f"--user-data-dir={self.perfil.resolve()}", "--no-first-run",
                    "--no-default-browser-check", "--window-size=1280,950"]
        if os.environ.get("AGENDA_SIN_VENTANA"):  # para las pruebas
            opciones += ["--headless=new", "--no-sandbox"]
        subprocess.Popen([ruta_chrome(), *opciones, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            time.sleep(0.5)
            if self._puerto():
                return
        raise SinNavegador("Chrome no abrió. Cierra las ventanas de esa cuenta y vuelve a intentarlo")

    def cdp(self, metodo, limite=60, **parametros):
        """Manda una orden y espera su respuesta. Los eventos que lleguen en medio se ignoran."""
        self.numero += 1
        try:
            self.ws.send(json.dumps({"id": self.numero, "method": metodo, "params": parametros}))
            fin = time.monotonic() + limite
            while True:
                mensaje = json.loads(self.ws.recv(timeout=max(0.1, fin - time.monotonic())))
                if mensaje.get("id") == self.numero:
                    break
        except Exception as e:
            raise SinNavegador(f"Chrome dejó de contestar ({type(e).__name__})") from None
        if "error" in mensaje:
            raise SinNavegador(f"Chrome rechazó una orden: {mensaje['error'].get('message')}")
        return mensaje["result"]

    def ir(self, direccion, reposo=1.5):
        self.cdp("Page.navigate", url=direccion)
        time.sleep(0.5)
        self.esperar("document.readyState === 'complete'", 45)
        time.sleep(reposo)

    def evaluar(self, js):
        r = self.cdp("Runtime.evaluate", expression=js, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise SinNavegador("La página cambió mientras se usaba")
        return r["result"].get("value")

    def esperar(self, js, limite=20):
        """Espera a que `js` dé algo verdadero. Devuelve si llegó a pasar."""
        fin = time.monotonic() + limite
        while time.monotonic() < fin:
            if self.evaluar(f"Boolean({js})"):
                return True
            time.sleep(0.4)
        return False

    def clic(self, js, reposo=0.8):
        """Hace clic de verdad en el elemento que devuelve `js`. Devuelve False si no está."""
        lugar = f"""(() => {{ const e = {js}; if (!e) return null; e.scrollIntoView({{block: 'center'}});
            const r = e.getBoundingClientRect();
            return r.width ? {{x: r.x + r.width / 2, y: r.y + r.height / 2}} : null; }})()"""
        if not self.evaluar(lugar):
            return False
        time.sleep(0.3)  # que termine el desplazamiento
        punto = self.evaluar(lugar)
        if not punto:
            return False
        for tipo in ("mouseMoved", "mousePressed", "mouseReleased"):
            self.cdp("Input.dispatchMouseEvent", type=tipo, button="none" if tipo == "mouseMoved" else "left",
                     clickCount=0 if tipo == "mouseMoved" else 1, **punto)
        time.sleep(reposo)
        return True

    def escribir(self, texto):
        self.cdp("Input.insertText", text=texto)
        time.sleep(0.1)

    def tecla(self, nombre, codigo, **extra):
        for tipo in ("keyDown", "keyUp"):
            self.cdp("Input.dispatchKeyEvent", type=tipo, key=nombre, code=nombre, windowsVirtualKeyCode=codigo, **extra)
        time.sleep(0.1)

    def adjuntar(self, selector, archivo):
        raiz = self.cdp("DOM.getDocument", depth=0)["root"]["nodeId"]
        nodo = self.cdp("DOM.querySelector", nodeId=raiz, selector=selector)["nodeId"]
        self.cdp("DOM.setFileInputFiles", nodeId=nodo, files=[str(Path(archivo).resolve())])

    def capturar(self, archivo):
        Path(archivo).parent.mkdir(parents=True, exist_ok=True)
        Path(archivo).write_bytes(base64.b64decode(self.cdp("Page.captureScreenshot", format="png")["data"]))

    def cerrar(self):
        """Cierra Chrome si lo abrió este programa; si ya estaba abierto, solo su pestaña."""
        try:
            self.cdp("Browser.close" if self.propio else "Page.close", limite=5)
        except SinNavegador:
            pass  # al cerrarse, Chrome a veces ya no contesta
        self.ws.close()
        for _ in range(40):  # si no se espera, el siguiente video se engancharía a un Chrome que se está cerrando
            if not self.propio or not self._puerto():
                return
            time.sleep(0.25)
