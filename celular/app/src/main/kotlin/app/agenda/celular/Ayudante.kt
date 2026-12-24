package app.agenda.celular

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.graphics.Rect
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.Toast

/**
 * Deja TikTok en la cuenta de la publicación, avanza hasta la última pantalla y pega la descripción. Es opcional: la
 * persona lo activa en Accesibilidad. Solo ve TikTok, solo trabaja después de tocar «Publicar» y **nunca
 * publica**: al dejar la descripción puesta se apaga y el último botón lo toca la persona.
 */
class Ayudante : AccessibilityService() {
    private var ultimoToque = 0L

    private val reloj = Handler(Looper.getMainLooper())
    private val revisar = object : Runnable {
        override fun run() {
            cambio?.let(::cambiarCuenta) ?: avanzar()
            if (pendiente != null || cambio != null) reloj.postDelayed(this, 500)
        }
    }

    /** Un cambio en TikTok solo despierta la revisión: su editor de video no avisa cuando termina de abrir. */
    override fun onAccessibilityEvent(evento: AccessibilityEvent) {
        if ((pendiente != null || cambio != null) && !reloj.hasCallbacks(revisar)) reloj.post(revisar)
    }

    override fun onServiceConnected() { conectado = true }

    override fun onDestroy() {
        conectado = false
        reloj.removeCallbacks(revisar)
        super.onDestroy()
    }

    /** Lee en el perfil qué cuenta está abierta y, si es otra, la cambia. Sin leer el @ correcto no se manda nada. */
    private fun cambiarCuenta(c: Cambio) {
        val ahora = SystemClock.elapsedRealtime()
        if (ahora > c.hasta) return terminar(c, "No pude comprobar qué cuenta está abierta en TikTok.")
        val raiz = rootInActiveWindow ?: return
        if (raiz.packageName !in serviceInfo.packageNames || ahora - ultimoToque < 1500) return

        // 1. La lista de cuentas está abierta: se elige la que toca.
        if (buscar(raiz) { it.isVisibleToUser && rotulo(it) in AGREGAR } != null) {
            if (c.elegida) {
                if (ahora - ultimoToque > 6000) terminar(c, "TikTok no cambió a @${c.usuario}.")
                return
            }
            val fila = buscar(raiz) { it.isVisibleToUser && rotulo(it)?.removePrefix("@") == c.usuario }
            if (c.listaDesde == 0L) c.listaDesde = ahora
            if (fila != null && tocar(fila)) { c.elegida = true; c.enPerfil = false; c.hasta = ahora + 40_000 }
            else if (ahora - c.listaDesde > 4000) terminar(c, "@${c.usuario} no aparece entre las cuentas de este TikTok. Agrégala una vez ahí: Perfil, el nombre de arriba, Agregar cuenta.")
            return
        }

        // 2. Al perfil. Se vuelve a tocar tras cambiar, porque TikTok regresa al inicio.
        val pestana = buscar(raiz) { it.isVisibleToUser && rotulo(it) in PERFIL && abajo(it) } ?: return
        if (!c.enPerfil) { if (tocar(pestana)) c.enPerfil = true; return }

        // 3. ¿Qué cuenta es?
        val arroba = buscar(raiz) { it.isVisibleToUser && lugar(it) < .5f && rotulo(it)?.matches(ARROBA) == true } ?: return
        val abierta = rotulo(arroba)!!.removePrefix("@")
        if (abierta == c.usuario) return terminar(c, null)
        if (c.elegida && ahora - ultimoToque < 6000) return  // recién cambió y todavía pinta el perfil anterior
        if (c.elegida) return terminar(c, "TikTok sigue en @$abierta.")

        // 4. Abrir la lista. Hay varias maneras según la versión de TikTok: se prueba una cada vez.
        if (ahora - ultimoToque < 3000) return
        when (c.intento++) {
            0 -> buscar(raiz) { it.isVisibleToUser && rotulo(it) in CAMBIAR }?.let(::tocar)
            1 -> nombreSobre(raiz, arroba)?.let(::tocar)
            2 -> tocar(pestana, AccessibilityNodeInfo.ACTION_LONG_CLICK)
            else -> terminar(c, "No encontré dónde cambiar de cuenta. TikTok está en @$abierta.")
        }
    }

    /** Vuelve a la app: ella manda el video o explica qué faltó. */
    private fun terminar(c: Cambio, falla: String?) {
        cambio = null
        resultado = Resultado(c.id, falla)
        startActivity(Intent(this, Principal::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP))
    }

    private fun tocar(n: AccessibilityNodeInfo, accion: Int = AccessibilityNodeInfo.ACTION_CLICK): Boolean {
        var toque: AccessibilityNodeInfo? = n
        while (toque != null && !(if (accion == AccessibilityNodeInfo.ACTION_CLICK) toque.isClickable else toque.isLongClickable)) toque = toque.parent
        return (toque?.performAction(accion) == true).also { if (it) ultimoToque = SystemClock.elapsedRealtime() }
    }

    private fun lugar(n: AccessibilityNodeInfo) = Rect().also(n::getBoundsInScreen).centerY().toFloat() / resources.displayMetrics.heightPixels

    /** El nombre del perfil abre la lista de cuentas: es el texto que se puede tocar justo encima del @. */
    private fun nombreSobre(raiz: AccessibilityNodeInfo, arroba: AccessibilityNodeInfo): AccessibilityNodeInfo? {
        val a = Rect().also(arroba::getBoundsInScreen)
        val r = Rect()
        var mejor: AccessibilityNodeInfo? = null
        var fondo = 0
        buscar(raiz) { n ->
            n.getBoundsInScreen(r)
            if (n.isVisibleToUser && n.isClickable && !n.text.isNullOrBlank() && r.bottom <= a.top + 8 && r.bottom > fondo && r.left < a.right && r.right > a.left) { mejor = n; fondo = r.bottom }
            false
        }
        return mejor
    }

    private fun abajo(n: AccessibilityNodeInfo) = lugar(n) > .85f

    private fun avanzar() {
        val texto = pendiente ?: return
        if (SystemClock.elapsedRealtime() > hasta) { pendiente = null; return }
        val raiz = rootInActiveWindow ?: return
        if (raiz.packageName !in serviceInfo.packageNames) return  // se fue a otra app
        val campos = mutableListOf<AccessibilityNodeInfo>()
        buscar(raiz) { if (it.isEditable && it.isVisibleToUser) campos += it; false }
        val campo = campos.maxByOrNull(::lugar)  // con fotos hay un título encima: la descripción es la de abajo
        val publicar = buscar(raiz) { it.isVisibleToUser && rotulo(it) in PUBLICAR }
        if (campo != null && publicar != null) {
            if (listoDesde == 0L) listoDesde = SystemClock.elapsedRealtime()
            // Con fotos se espera a que estén los dos campos, para no escribir la descripción en el título.
            if (fotos && campos.size < 2 && SystemClock.elapsedRealtime() - listoDesde < 4000) return
            pendiente = null
            if (campo.text.isNullOrBlank() || campo.isShowingHintText) {
                campo.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, Bundle().apply {
                    putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, texto)
                })
            }
            Toast.makeText(this, "Listo. Revísalo y toca Publicar", Toast.LENGTH_LONG).show()
            return
        }
        if (campo != null || SystemClock.elapsedRealtime() - ultimoToque < 1500) return
        // Al recibir el video, TikTok pregunta primero si va como video (o foto) o como mensaje.
        val pregunta = buscar(raiz) { it.isVisibleToUser && rotulo(it) in MENSAJE } != null
        val seguir = buscar(raiz) { it.isVisibleToUser && it.isEnabled && (rotulo(it) in SEGUIR || pregunta && rotulo(it) in COMO) } ?: return
        if (rotulo(seguir) in SEGUIR) {  // en el editor: que TikTok alcance a cargar el sonido
            if (editorDesde == 0L) editorDesde = SystemClock.elapsedRealtime()
            if (SystemClock.elapsedRealtime() - editorDesde < 4000) return
        }
        tocar(seguir)
    }

    override fun onInterrupt() = Unit

    private fun rotulo(n: AccessibilityNodeInfo) = (n.text?.takeIf { it.isNotBlank() } ?: n.contentDescription)?.toString()?.trim()?.lowercase()

    private fun buscar(n: AccessibilityNodeInfo, vale: (AccessibilityNodeInfo) -> Boolean): AccessibilityNodeInfo? {
        if (vale(n)) return n
        for (i in 0 until n.childCount) n.getChild(i)?.let { hijo -> buscar(hijo, vale)?.let { return it } }
        return null
    }

    private class Cambio(val id: String, val usuario: String) {
        var hasta = SystemClock.elapsedRealtime() + 40_000
        var enPerfil = false   // ya se tocó la pestaña
        var elegida = false    // ya se tocó la cuenta en la lista
        var intento = 0
        var listaDesde = 0L
    }

    /** `falla` es null cuando TikTok quedó en la cuenta correcta. */
    class Resultado(val id: String, val falla: String?)

    companion object {
        private val PERFIL = setOf("profile", "perfil")
        private val CAMBIAR = setOf("switch account", "switch accounts", "cambiar de cuenta", "cambiar cuenta")
        private val AGREGAR = setOf("add account", "add another account", "agregar cuenta", "agregar otra cuenta", "añadir cuenta", "añadir otra cuenta")
        private val ARROBA = Regex("@[\\w.]{2,24}")
        /** Al actualizar la app, Android puede dejarlo encendido en Ajustes pero sin conectar. */
        @Volatile var conectado = false
            private set
        private var cambio: Cambio? = null
        private var resultado: Resultado? = null

        fun cambiar(id: String, usuario: String) { pendiente = null; resultado = null; cambio = Cambio(id, usuario.lowercase()) }

        /** Lo que pasó con el último cambio, una sola vez. Si la persona volvió antes de tiempo, se cancela. */
        fun recoger(): Resultado? { cambio = null; return resultado.also { resultado = null } }

        private val SEGUIR = setOf("next", "siguiente")
        private val MENSAJE = setOf("message", "mensaje")
        private val COMO = setOf("video", "photo", "photos", "foto", "fotos")
        private val PUBLICAR = setOf("post", "publicar")
        private var pendiente: String? = null
        private var hasta = 0L
        private var editorDesde = 0L
        private var listoDesde = 0L
        private var fotos = false

        fun encargar(texto: String, sonFotos: Boolean) {
            pendiente = texto
            fotos = sonFotos
            editorDesde = 0L
            listoDesde = 0L
            hasta = SystemClock.elapsedRealtime() + 120_000
        }
    }
}
