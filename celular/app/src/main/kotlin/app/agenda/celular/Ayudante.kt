package app.agenda.celular

import android.accessibilityservice.AccessibilityService
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.Toast

/**
 * Avanza por TikTok hasta la última pantalla y pega la descripción. Es opcional: la persona lo activa en
 * Accesibilidad. Solo ve TikTok, solo trabaja después de tocar «Publicar en TikTok» y **nunca publica**:
 * al dejar la descripción puesta se apaga y el último botón lo toca la persona.
 */
class Ayudante : AccessibilityService() {
    private var ultimoToque = 0L

    private val reloj = Handler(Looper.getMainLooper())
    private val revisar = object : Runnable {
        override fun run() {
            avanzar()
            if (pendiente != null) reloj.postDelayed(this, 500)
        }
    }

    /** Un cambio en TikTok solo despierta la revisión: su editor de video no avisa cuando termina de abrir. */
    override fun onAccessibilityEvent(evento: AccessibilityEvent) {
        if (pendiente != null && !reloj.hasCallbacks(revisar)) reloj.post(revisar)
    }

    override fun onDestroy() {
        reloj.removeCallbacks(revisar)
        super.onDestroy()
    }

    private fun avanzar() {
        val texto = pendiente ?: return
        if (SystemClock.elapsedRealtime() > hasta) { pendiente = null; return }
        val raiz = rootInActiveWindow ?: return
        if (raiz.packageName !in serviceInfo.packageNames) return  // se fue a otra app
        val campo = buscar(raiz) { it.isEditable && it.isVisibleToUser }
        val publicar = buscar(raiz) { it.isVisibleToUser && rotulo(it) in PUBLICAR }
        if (campo != null && publicar != null) {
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
        // Al recibir el video, TikTok pregunta primero si va como video o como mensaje.
        val pregunta = buscar(raiz) { it.isVisibleToUser && rotulo(it) in MENSAJE } != null
        val seguir = buscar(raiz) { it.isVisibleToUser && it.isEnabled && (rotulo(it) in SEGUIR || pregunta && rotulo(it) == "video") } ?: return
        if (rotulo(seguir) in SEGUIR) {  // en el editor: que TikTok alcance a cargar el sonido
            if (editorDesde == 0L) editorDesde = SystemClock.elapsedRealtime()
            if (SystemClock.elapsedRealtime() - editorDesde < 4000) return
        }
        var toque: AccessibilityNodeInfo? = seguir
        while (toque != null && !toque.isClickable) toque = toque.parent
        if (toque?.performAction(AccessibilityNodeInfo.ACTION_CLICK) == true) ultimoToque = SystemClock.elapsedRealtime()
    }

    override fun onInterrupt() = Unit

    private fun rotulo(n: AccessibilityNodeInfo) = (n.text ?: n.contentDescription)?.toString()?.trim()?.lowercase()

    private fun buscar(n: AccessibilityNodeInfo, vale: (AccessibilityNodeInfo) -> Boolean): AccessibilityNodeInfo? {
        if (vale(n)) return n
        for (i in 0 until n.childCount) n.getChild(i)?.let { hijo -> buscar(hijo, vale)?.let { return it } }
        return null
    }

    companion object {
        private val SEGUIR = setOf("next", "siguiente")
        private val MENSAJE = setOf("message", "mensaje")
        private val PUBLICAR = setOf("post", "publicar")
        private var pendiente: String? = null
        private var hasta = 0L
        private var editorDesde = 0L

        fun encargar(texto: String) {
            pendiente = texto
            editorDesde = 0L
            hasta = SystemClock.elapsedRealtime() + 120_000
        }
    }
}
