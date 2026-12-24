package app.agenda.celular

import android.animation.ObjectAnimator
import android.animation.PropertyValuesHolder
import android.app.Activity
import android.app.KeyguardManager
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.widget.LinearLayout
import android.widget.LinearLayout.LayoutParams

/** Lo que se ve cuando suena: enciende la pantalla y sale encima del bloqueo. El sonido es del aviso, no de aquí. */
class Alarma : Activity() {
    override fun onCreate(estado: Bundle?) {
        super.onCreate(estado)
        val biblioteca = Biblioteca.de(this)
        val p = intent.data?.lastPathSegment?.let(biblioteca::pieza)?.takeIf { it.publicado == 0L } ?: return finish()
        setShowWhenLocked(true)
        setTurnScreenOn(true)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        val publicar = boton("Publicar ahora", Tono.FUERTE) {
            val ir = { startActivity(Recordatorio.abrir(this, p, Recordatorio.PUBLICAR)); finish() }
            val bloqueo = getSystemService(KeyguardManager::class.java)
            if (!bloqueo.isKeyguardLocked) ir()
            else bloqueo.requestDismissKeyguard(this, object : KeyguardManager.KeyguardDismissCallback() { override fun onDismissSucceeded() { ir() } })
        }
        val raiz = columna().apply {
            setPadding(dp(24), dp(32), dp(24), dp(24))
            clipToPadding = false  // el botón que late no se corta en la orilla
            addView(letra("Hora de publicar", 34f, true).apply { gravity = Gravity.CENTER }, ancho())
            addView(fila().apply {
                gravity = Gravity.CENTER
                addView(circulo(p.cuenta.ifEmpty { "TikTok" }, tono(p.color), 32))
                addView(letra(if (p.usuario.isEmpty()) "TikTok" else "@${p.usuario}", 18f, true, renglones = 1).apply { setPadding(dp(10), 0, 0, 0) })
            }, ancho(arriba = 12))
            val foto = Portada(context).apply { setBackgroundColor(getColor(R.color.hueco)); redondear(24) }
            addView(foto, LayoutParams(MATCH_PARENT, 0, 1f).apply { topMargin = dp(24) })
            Thread { biblioteca.imagen(p, false)?.let { runOnUiThread { foto.setImageBitmap(it) } } }.start()
            addView(letra(p.titulo, 22f, true, renglones = 2).apply { gravity = Gravity.CENTER }, ancho(arriba = 18))
            addView(publicar, ancho(arriba = 22))
            addView(LinearLayout(context).apply {
                addView(boton("En 10 min", Tono.SUAVE) { Recordatorio.luego(this@Alarma, p); finish() }, reparte())
                addView(boton("Callar", Tono.SUAVE) { Recordatorio.callarTodo(this@Alarma); finish() }, reparte().apply { marginStart = dp(10) })
            }, ancho(arriba = 10))
        }
        raiz.setOnApplyWindowInsetsListener { v, i ->
            @Suppress("DEPRECATION")
            v.setPadding(dp(24), dp(32) + i.systemWindowInsetTop, dp(24), dp(24) + i.systemWindowInsetBottom)
            i
        }
        setContentView(raiz)
        ObjectAnimator.ofPropertyValuesHolder(publicar, PropertyValuesHolder.ofFloat(View.SCALE_X, 1.04f), PropertyValuesHolder.ofFloat(View.SCALE_Y, 1.04f)).apply {
            duration = 550; repeatCount = ObjectAnimator.INFINITE; repeatMode = ObjectAnimator.REVERSE; start()
        }
        raiz.postDelayed({ if (!isFinishing) finish() }, Recordatorio.SUENA)
    }
}
