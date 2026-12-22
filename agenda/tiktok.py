"""TikTok, sin terceros: deja el video programado en TikTok Studio, que lo publica por su cuenta.

La API de TikTok no aprueba programas para subir videos a las cuentas propias, así que se usa su página
con la sesión que tú iniciaste, llenando el mismo formulario que llenarías a mano. TikTok guarda el video y lo
publica a la hora, aunque la computadora esté apagada. Su tope es programar con diez días de anticipación.

Regla de oro: ante la duda no se pulsa «Programar». Cada dato se vuelve a leer después de ponerlo.
"""
import re
import time
from datetime import timedelta

from .navegador import Navegador, SinNavegador, abrir_normal

SITIO = "https://www.tiktok.com"
VENTANA = timedelta(days=9, hours=12)     # TikTok acepta diez días; se deja un margen
SUBIDA = 15 * 60                          # segundos de espera para que termine de subir

EDITOR = "document.querySelector('[data-e2e=caption_container] [contenteditable=true]')"
HORARIO = "document.querySelector('[data-e2e=schedule_container]')"
RADIO = "document.querySelector('input[type=radio][value=schedule]')"
ETIQUETA_IA = "document.querySelector('[data-e2e=aigc_container] input[type=checkbox]')"
PUBLICAR = "document.querySelector('[data-e2e=post_video_button]')"


class NoSeProgramo(Exception):
    """No quedó programado. Es seguro volver a intentarlo."""


class HaceFaltaPersona(NoSeProgramo):
    """No sirve repetir: hay que iniciar sesión o corregir algo."""


class Dudoso(Exception):
    """Se pulsó «Programar» y no se pudo confirmar. Hay que mirarlo en TikTok."""


def _boton(*textos, dentro="document"):
    """JS que encuentra un botón visible por su texto exacto, en español o en inglés."""
    patron = "|".join(textos)
    return (f"[...{dentro}.querySelectorAll('button')].find(b => b.getBoundingClientRect().width && !b.disabled "
            f"&& /^({patron})$/i.test(b.innerText.trim()))")


def _en_dialogo(*textos):
    return f"[...document.querySelectorAll('[role=dialog]')].map(d => {_boton(*textos, dentro='d')}).find(Boolean)"


def usuario(nav):
    """El nombre de usuario con sesión abierta en ese Chrome, o None."""
    return nav.evaluar("""fetch('/passport/web/account/info/?aid=1988', {credentials: 'include'})
        .then(r => r.json()).then(j => j.data && j.data.username || null).catch(() => null)""")


def abrir_sesion(perfil):
    """Abre la página de inicio de sesión y deja la ventana para que entres tú."""
    abrir_normal(perfil, f"{SITIO}/login")


def leer_sesion(perfil):
    """Mira quién inició sesión en ese perfil. La ventana donde entró tiene que estar cerrada."""
    nav = Navegador(perfil, f"{SITIO}/tiktokstudio/upload")
    try:
        return usuario(nav)
    finally:
        nav.cerrar()


def programar(perfil, esperado, video, texto, cuando, ia, antes_de_programar, captura):
    """Deja `video` programado para `cuando` (en la hora de esta computadora, múltiplo de cinco minutos)."""
    try:
        nav = Navegador(perfil, f"{SITIO}/tiktokstudio/upload")
    except SinNavegador as e:
        raise NoSeProgramo(str(e)) from None
    pulsado = False

    def al_pulsar():
        nonlocal pulsado
        antes_de_programar()
        pulsado = True
    try:
        _comprobar_sesion(nav, esperado)
        _subir(nav, video)
        _poner_texto(nav, texto)
        _marcar_ia(nav, ia)
        _poner_hora(nav, cuando)
        _confirmar(nav, al_pulsar)
    except Exception as e:
        try:
            nav.capturar(captura)
        except SinNavegador:
            pass
        if isinstance(e, (NoSeProgramo, Dudoso)):
            raise
        if pulsado:
            raise Dudoso(f"TikTok no confirmó ({e})") from None
        raise NoSeProgramo(str(e) if isinstance(e, SinNavegador) else f"Fallo interno ({type(e).__name__})") from None
    finally:
        nav.cerrar()


def _comprobar_sesion(nav, esperado):
    quien = usuario(nav)
    if not quien:
        raise HaceFaltaPersona("Se cerró la sesión de TikTok. Vuelve a conectarla en Cuentas")
    if quien.lower() != esperado.lower():
        raise HaceFaltaPersona(f"Ese Chrome tiene abierta @{quien} y esta cuenta es @{esperado}. No se subió nada")


def _cerrar_avisos(nav):
    """TikTok a veces ofrece activar revisiones automáticas. No se cambia ningún ajuste: se cancela."""
    nav.clic(_en_dialogo("cancel", "cancelar", "not now", "ahora no", "got it", "entendido"))


def _subir(nav, video):
    if not nav.esperar("document.querySelector('input[type=file]')", 40):
        raise NoSeProgramo("TikTok Studio no terminó de abrir")
    nav.adjuntar("input[type=file]", video)
    # Al terminar, TikTok pone el nombre del archivo en la descripción: escribir antes se perdería.
    listo = "/uploaded|subido|cargado/i.test(document.querySelector('[data-e2e=upload_status_container]')?.innerText || '')"
    if not nav.esperar(f"{listo} && {EDITOR}", SUBIDA):
        raise NoSeProgramo("TikTok no terminó de recibir el video")
    time.sleep(2)
    _cerrar_avisos(nav)


def _poner_texto(nav, texto):
    nav.clic(EDITOR)
    if not nav.evaluar(f"{EDITOR}.contains(document.activeElement)"):
        nav.evaluar(f"{EDITOR}.focus()")
    if not nav.evaluar(f"{EDITOR}.contains(document.activeElement)"):
        raise NoSeProgramo("No se pudo escribir la descripción en TikTok")
    nav.tecla("a", 65, modifiers=2, commands=["selectAll"])
    nav.tecla("Backspace", 8)
    for i, renglon in enumerate(texto.split("\n")):
        if i:
            nav.tecla("Enter", 13, modifiers=8, text="\r")  # con Mayúsculas: solo, Enter acepta un hashtag sugerido
        if renglon:
            nav.escribir(renglon)
            if "#" in renglon:
                nav.tecla("Escape", 27)  # cierra las sugerencias
    time.sleep(1.5)

    def letras(t):
        return re.sub(r"[\W_]+", "", t or "")
    if letras(nav.evaluar(f"{EDITOR}.innerText")) != letras(texto):
        raise NoSeProgramo("TikTok no conservó la descripción completa")


def _marcar_ia(nav, ia):
    # La casilla existe desde el principio, pero escondida: hasta abrir «Mostrar más» no se puede pulsar.
    a_la_vista = f"{ETIQUETA_IA}?.parentElement.getBoundingClientRect().width"
    if not nav.evaluar(f"Boolean({a_la_vista})"):
        nav.clic("[...document.querySelectorAll('[data-e2e=advanced_settings_container] *, div, span')]"
                 ".filter(e => /^(show more|mostrar más|ver más)$/i.test((e.innerText || '').trim())).pop()")
    if not nav.esperar(a_la_vista, 8):
        if ia:
            raise NoSeProgramo("No apareció la etiqueta de contenido con IA de TikTok")
        return
    if nav.evaluar(f"{ETIQUETA_IA}.checked") != ia:
        # la casilla real es invisible: se pulsa el interruptor que la envuelve
        nav.clic(f"(e => {{ while (e && e.getBoundingClientRect().width < 16) e = e.parentElement; return e; }})({ETIQUETA_IA})")
        nav.clic(_en_dialogo("turn on", "activar"))
    if nav.evaluar(f"{ETIQUETA_IA}.checked") != ia:
        raise NoSeProgramo("No se pudo poner la etiqueta de contenido con IA en TikTok")


def _poner_hora(nav, cuando):
    nav.clic(f"({RADIO})?.closest('label')", 1.5)
    nav.clic(_en_dialogo("allow", "permitir"), 1.5)  # TikTok pide guardar el video hasta la hora
    if not nav.evaluar(f"{RADIO}?.checked"):
        raise HaceFaltaPersona("Esta cuenta de TikTok no deja programar desde la web")

    nuevo = f"{HORARIO}.querySelectorAll('[role=combobox][aria-haspopup]').length > 1"
    if not nav.esperar(f"{nuevo} || {HORARIO}.querySelectorAll('input:not([type=radio])').length > 1", 10):
        raise NoSeProgramo("TikTok no mostró la fecha y la hora")
    # TikTok cambia de formulario por cuentas: unas ven el nuevo antes que otras.
    (_elegir_hora_nueva if nav.evaluar(nuevo) else _elegir_hora_anterior)(nav, cuando)


MESES = {m: i // 2 + 1 for i, m in enumerate(
    "jan ene feb feb mar mar apr abr may may jun jun jul jul aug ago sep sep oct oct nov nov dec dic".split())}


def _leer_fecha(texto):
    """«Dec 22, 2026» o «22 dic 2026» → (2026, 12, 22). Si no se entiende, None."""
    texto = (texto or "").lower()
    anio, dia = re.search(r"\b(20\d\d)\b", texto), re.search(r"\b(\d{1,2})\b", texto)
    mes = next((MESES[p[:3]] for p in re.findall(r"[a-z]{3,}", texto) if p[:3] in MESES), None)
    return (int(anio[1]), mes, int(dia[1])) if anio and dia and mes else None


def _elegir_hora_nueva(nav, cuando):
    def campo(n):
        return f"{HORARIO}.querySelectorAll('[role=combobox][aria-haspopup]')[{n}]"

    def fecha():
        return _leer_fecha(nav.evaluar(f"{campo(0)}?.innerText"))
    actual, dia = fecha(), (cuando.year, cuando.month, cuando.day)
    if not actual:
        raise NoSeProgramo("No se entendió la fecha que enseña TikTok")
    if actual != dia:
        nav.clic(campo(0))
        for _ in range((dia[0] - actual[0]) * 12 + dia[1] - actual[1]):
            nav.clic("document.querySelector('[class*=DatePicker__header] [id$=next-button]')")
        nav.clic("[...document.querySelectorAll('button[class*=DatePicker__day]')].find(b => !b.disabled "
                 f"&& b.dataset.outside === 'false' && b.innerText.trim() === '{cuando.day}')")
        if fecha() != dia:
            raise NoSeProgramo("No se pudo elegir el día en TikTok")

    columnas = "document.querySelectorAll('[class*=TimePicker__wheel] [role=listbox]')"
    if not nav.evaluar(f"{columnas}.length"):
        nav.clic(campo(1))
    for columna, valor in enumerate((f"{cuando:%H}", f"{cuando:%M}")):
        nav.clic(f"[...({columnas}[{columna}]?.querySelectorAll('[role=option]') || [])]"
                 f".find(b => b.innerText.trim() === '{valor}')")
    if not nav.esperar(f"{campo(1)}?.innerText.trim() === '{cuando:%H:%M}'", 4):
        raise NoSeProgramo("No se pudo elegir la hora en TikTok")
    nav.tecla("Escape", 27)
    if fecha() != dia:  # se vuelve a leer: cambiar la hora no debe mover el día
        raise NoSeProgramo("TikTok movió el día al elegir la hora")


def _elegir_hora_anterior(nav, cuando):
    def campo(patron):
        return f"[...{HORARIO}.querySelectorAll('input')].find(i => /{patron}/.test(i.value))"
    fecha, hora = campo(r"^\d{4}-\d{2}-\d{2}$"), campo(r"^\d{1,2}:\d{2}")
    if not nav.esperar(f"{fecha} && {hora}", 10):
        raise NoSeProgramo("TikTok no mostró la fecha y la hora")

    dia = cuando.strftime("%Y-%m-%d")
    if nav.evaluar(f"{fecha}.value") != dia:
        nav.clic(fecha)
        elegible = (f"[...document.querySelectorAll('span.day, [class*=day]')].find(e => !e.children.length "
                    f"&& e.innerText.trim() === '{cuando.day}' && e.getBoundingClientRect().width "
                    f"&& e.classList.contains('valid'))")
        if nav.evaluar(f"!{elegible}"):  # está en el mes que sigue
            nav.clic("[...document.querySelectorAll('[class*=calendar] [class*=arrow]')]"
                     ".filter(e => e.getBoundingClientRect().width).pop()")
        nav.clic(elegible)
    if nav.evaluar(f"{fecha}?.value") != dia:
        raise NoSeProgramo("No se pudo elegir el día en TikTok")

    nav.clic(hora)
    for valor, columna in ((f"{cuando:%H}", 0), (f"{cuando:%M}", -1)):  # las dos columnas comparten números
        nav.clic(f"[...document.querySelectorAll('[class*=timepicker-option-item], [class*=timepicker-option-text]')]"
                 f".filter(e => !e.children.length && e.innerText.trim() === '{valor}').at({columna})")
    if nav.evaluar(f"({hora})?.value") != f"{cuando:%H:%M}":
        raise NoSeProgramo("No se pudo elegir la hora en TikTok")
    nav.tecla("Escape", 27)


def _confirmar(nav, al_pulsar):
    if not nav.esperar(f"{PUBLICAR} && !{PUBLICAR}.disabled && /^(schedule|programar)$/i.test({PUBLICAR}.innerText.trim())", 30):
        raise NoSeProgramo("El botón de TikTok no dice «Programar»: no se pulsó")
    al_pulsar()
    nav.clic(PUBLICAR, 3)  # una sola vez
    # Si la revisión del video sigue en curso, TikTok pregunta si continuar; con «Programar» marcado, programa.
    seguir = _en_dialogo("post now", "publicar ahora", "continue", "continuar", "schedule", "programar")
    listo = "!location.pathname.includes('/upload')"
    if not nav.esperar(f"{listo} || {seguir}", 30):
        raise Dudoso("TikTok no confirmó que quedara programado")
    if not nav.evaluar(listo):
        nav.clic(seguir, 3)
        if not nav.esperar(listo, 30):
            raise Dudoso("TikTok no confirmó que quedara programado")
