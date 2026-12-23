package app.agenda.celular

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.ComponentName
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Outline
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.text.format.DateUtils
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.ViewOutlineProvider
import android.view.WindowInsets
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import android.widget.VideoView
import java.util.concurrent.Executors

/** La única pantalla: arriba el que toca, listo para publicar; abajo los que siguen y los que ya salieron. */
class Principal : Activity() {
    private lateinit var biblioteca: Biblioteca
    private lateinit var hoja: LinearLayout
    private lateinit var rollo: ScrollView
    private val aparte = Executors.newSingleThreadExecutor()
    private val internet = Executors.newSingleThreadExecutor()
    private var elegida: String? = null
    private var enTikTok: String? = null  // el que se mandó a TikTok y falta saber si salió
    private var pregunta: AlertDialog? = null

    override fun onCreate(estado: Bundle?) {
        super.onCreate(estado)
        biblioteca = Biblioteca.de(this)
        enTikTok = getPreferences(MODE_PRIVATE).getString("en_tiktok", null)
        hoja = columna().apply { setPadding(dp(16), dp(12), dp(16), dp(28)) }
        rollo = ScrollView(this).apply { addView(hoja) }
        if (Build.VERSION.SDK_INT >= 30) rollo.setOnApplyWindowInsetsListener { v, i ->
            val b = i.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
            v.setPadding(b.left, b.top, b.right, b.bottom)
            i
        } else rollo.fitsSystemWindows = true
        setContentView(rollo)
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != 0)
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        Cartero.poner(this)
        if (estado == null) atender(intent)
    }

    override fun onNewIntent(orden: Intent) {
        super.onNewIntent(orden)
        atender(orden)
    }

    override fun onResume() {
        super.onResume()
        aparte.execute {
            val nuevos = runCatching { biblioteca.recibir() }.getOrElse { avisar("No pude leer lo que mandó el panel"); 0 }
            contar(nuevos)
            Recordatorio.poner(this)
            runOnUiThread { pintar(); preguntar() }
            mirarBuzon()
        }
    }

    private fun contar(nuevos: Int) {
        if (nuevos > 0) avisar(if (nuevos == 1) "Llegó 1 video nuevo" else "Llegaron $nuevos videos nuevos")
    }

    /** Baja lo nuevo y cuenta lo publicado. Sin internet no pasa nada: el `Cartero` lo repite. */
    private fun mirarBuzon() {
        if (isDestroyed) return
        internet.execute {
            val antes = biblioteca.todas() to biblioteca.vencido
            contar(runCatching { Buzon.pasar(this) }.getOrDefault(0))
            if (biblioteca.todas() to biblioteca.vencido != antes) {
                Recordatorio.poner(this)
                runOnUiThread { if (!isDestroyed) pintar() }
            }
        }
    }

    override fun onDestroy() {
        aparte.shutdown()
        internet.shutdown()
        pregunta?.dismiss()
        super.onDestroy()
    }

    private fun atender(orden: Intent) {
        if (orden.action == Intent.ACTION_SEND) {
            @Suppress("DEPRECATION") val uri = orden.getParcelableExtra<Uri>(Intent.EXTRA_STREAM) ?: return
            aparte.execute {
                val p = runCatching { biblioteca.agregar(uri) }.getOrNull()
                if (p == null) avisar("No se pudo guardar ese video")
                else runOnUiThread { elegida = p.id; pintar(); editar(p) }
            }
        } else orden.data?.lastPathSegment?.let { elegida = it }
    }

    // ── Publicar ──
    private fun publicar(p: Pieza) {
        val tiktok = TIKTOK.firstOrNull { packageManager.getLaunchIntentForPackage(it) != null }
            ?: return avisar("No encuentro TikTok en este celular")
        val texto = p.texto + " "  // el espacio cierra la lista de sugerencias del último hashtag
        val uri = Uri.parse("content://app.agenda.celular.videos/${p.archivo}")
        getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Descripción", texto))
        val envio = Intent(Intent.ACTION_SEND).setType("video/mp4").setPackage(tiktok)
            .putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        envio.clipData = ClipData.newRawUri("", uri)
        recordar(p.id)
        if (ayudanteActivo()) Ayudante.encargar(texto)
        else avisar("Toca Video, luego Siguiente, y pega la descripción")
        runCatching { startActivity(envio) }.onFailure { recordar(null); avisar("TikTok no aceptó el video") }
    }

    private fun recordar(id: String?) {
        enTikTok = id
        getPreferences(MODE_PRIVATE).edit().putString("en_tiktok", id).apply()
    }

    /** Al volver de TikTok. La app no puede saber si salió, así que lo pregunta. */
    private fun preguntar() {
        val p = enTikTok?.let { biblioteca.pieza(it) } ?: return
        if (p.publicado > 0 || pregunta?.isShowing == true) return
        pregunta = AlertDialog.Builder(this).setTitle("¿Ya se publicó?").setMessage(p.titulo)
            .setPositiveButton("Sí, ya salió") { _, _ -> recordar(null); marcar(p, System.currentTimeMillis()) }
            .setNegativeButton("Todavía no") { _, _ -> recordar(null) }.show()
    }

    private fun marcar(p: Pieza, momento: Long) {
        biblioteca.poner(p.copy(publicado = momento, devuelta = momento == 0L && p.delPanel))
        Recordatorio.poner(this)
        mirarBuzon()
        elegida = null
        pintar()
        rollo.scrollTo(0, 0)
    }

    private fun ayudanteActivo() = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)
        .orEmpty().split(':').any { ComponentName.unflattenFromString(it) == ComponentName(this, Ayudante::class.java) }

    // ── Pantalla ──
    private fun pintar() {
        hoja.removeAllViews()
        val (salieron, faltan) = biblioteca.todas().partition { it.publicado > 0 }
        val orden = faltan.sortedBy { if (it.cuando > 0) it.cuando else Long.MAX_VALUE }
        val actual = orden.find { it.id == elegida } ?: orden.firstOrNull()
        hoja.addView(letra("TikTok", 26f, true))
        hoja.addView(letra(when (faltan.size) { 0 -> "No falta ninguno por publicar"; 1 -> "Falta 1 video por publicar"; else -> "Faltan ${faltan.size} videos por publicar" }, 15f, color = R.color.suave))
        if (biblioteca.vencido) hoja.addView(letra("Hace una semana que no se abre el panel. Ábrelo y conecta el cable una vez para volver a recibir videos.", 15f, color = R.color.enlace), ancho(arriba = 12))
        if (actual == null) hoja.addView(vacio(), ancho(arriba = 16)) else hoja.addView(tarjeta(actual), ancho(arriba = 16))
        if (actual != null && !ayudanteActivo()) hoja.addView(ofrecerAyudante(), ancho(arriba = 12))
        val siguen = orden.filter { it != actual }
        if (siguen.isNotEmpty()) grupo("Siguen", siguen) { elegida = it.id; pintar(); rollo.smoothScrollTo(0, 0) }
        if (salieron.isNotEmpty()) grupo("Publicados", salieron.sortedByDescending { it.publicado }, ::opcionesDePublicado)
    }

    private fun tarjeta(p: Pieza) = columna().apply {
        background = caja(R.color.hoja, 20)
        setPadding(dp(16), dp(16), dp(16), dp(8))
        val fila = LinearLayout(context)
        fila.addView(portada(p, 116, 206).apply {
            contentDescription = "Ver el video ${p.titulo}"
            setOnClickListener { ver(p) }
        })
        fila.addView(columna().apply {
            setPadding(dp(16), 0, 0, 0)
            if (p.cuando > 0) addView(letra(fecha(p.cuando), 14f, true, if (p.cuando < System.currentTimeMillis()) R.color.enlace else R.color.suave))
            addView(letra(p.titulo, 20f, true), ancho(arriba = 2))
            addView(letra(p.texto.ifBlank { "Sin descripción" }, 15f, color = R.color.suave).apply { maxLines = 7; ellipsize = android.text.TextUtils.TruncateAt.END }, ancho(arriba = 8))
        }, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
        addView(fila)
        addView(boton("Publicar en TikTok", true) { publicar(p) }, ancho(arriba = 16))
        addView(LinearLayout(context).apply {
            addView(boton("Editar texto") { editar(p) }, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
            addView(boton("Ya lo publiqué") { marcar(p, System.currentTimeMillis()) }, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
        }, ancho(arriba = 4))
    }

    private fun grupo(nombre: String, piezas: List<Pieza>, alTocar: (Pieza) -> Unit) {
        hoja.addView(letra(nombre, 17f, true), ancho(arriba = 28, abajo = 8))
        hoja.addView(columna().apply {
            background = caja(R.color.hoja, 20)
            clipToOutline = true
            piezas.forEach { p ->
                addView(LinearLayout(context).apply {
                    gravity = Gravity.CENTER_VERTICAL
                    setPadding(dp(12), dp(10), dp(12), dp(10))
                    background = RippleDrawable(ColorStateList.valueOf(getColor(R.color.linea)), null, getDrawable(android.R.color.white))
                    addView(portada(p, 44, 78))
                    addView(columna().apply {
                        setPadding(dp(14), 0, 0, 0)
                        addView(letra(p.titulo, 16f, true).apply { maxLines = 2; ellipsize = android.text.TextUtils.TruncateAt.END })
                        val cuando = if (p.publicado > 0) p.publicado else p.cuando
                        addView(letra(if (cuando > 0) fecha(cuando) else "Sin hora", 14f, color = R.color.suave))
                    }, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
                    setOnClickListener { alTocar(p) }
                })
            }
        })
    }

    private fun vacio() = columna().apply {
        background = caja(R.color.hoja, 20)
        setPadding(dp(20), dp(24), dp(20), dp(24))
        addView(letra("Aquí van tus videos", 20f, true))
        addView(letra("Lo que agendes en el panel llega solo por internet. La primera vez, conecta el cable con el panel abierto. También puedes compartir un video desde tu galería y elegir Agenda.", 15f, color = R.color.suave), ancho(arriba = 6))
    }

    private fun ofrecerAyudante() = columna().apply {
        background = caja(R.color.hueco, 16, R.color.linea)
        setPadding(dp(16), dp(14), dp(16), dp(6))
        addView(letra("Que se llene solo", 16f, true))
        addView(letra("Activa el ayudante y la app avanza en TikTok y pega la descripción por ti. Tú solo tocas el último botón.", 14f, color = R.color.suave), ancho(arriba = 2))
        addView(boton("Activar ayudante") {
            AlertDialog.Builder(this@Principal).setTitle("Activar el ayudante")
                .setMessage("En la pantalla que sigue, entra a «Installed apps» (Apps instaladas), elige «Agenda: llenar TikTok» y enciéndelo.\n\nAndroid avisa que podrá ver la pantalla. Solo lo hace dentro de TikTok, durante los dos minutos siguientes a tocar «Publicar en TikTok», y no guarda ni manda lo que ve. Lo puedes apagar ahí mismo cuando quieras.")
                .setPositiveButton("Ir a Accesibilidad") { _, _ -> startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
                .setNegativeButton("Ahora no", null).show()
        })
    }

    private fun opcionesDePublicado(p: Pieza) {
        AlertDialog.Builder(this).setTitle(p.titulo)
            .setItems(arrayOf("Ver el video", "Devolver a pendientes", "Borrar del celular")) { _, cual ->
                when (cual) { 0 -> ver(p); 1 -> { marcar(p, 0) }; else -> borrar(p) }
            }.show()
    }

    private fun borrar(p: Pieza) {
        AlertDialog.Builder(this).setTitle("¿Borrar del celular?")
            .setMessage("Se quita «${p.titulo}» de esta app. Lo que está en TikTok no cambia.")
            .setPositiveButton("Borrar") { _, _ -> biblioteca.quitar(p); Recordatorio.poner(this); pintar() }
            .setNegativeButton("Cancelar", null).show()
    }

    private fun editar(p: Pieza) {
        val titulo = campo("Nombre, solo para ti", p.titulo, false)
        val texto = campo("Descripción y hashtags", p.texto, true)
        val cuerpo = columna().apply {
            setPadding(dp(24), dp(8), dp(24), 0)
            addView(letra("Nombre, solo para ti", 14f, color = R.color.suave)); addView(titulo, ancho())
            addView(letra("Descripción y hashtags", 14f, color = R.color.suave), ancho(arriba = 12)); addView(texto, ancho())
        }
        val b = AlertDialog.Builder(this).setTitle("Editar").setView(ScrollView(this).apply { addView(cuerpo) })
            .setPositiveButton("Guardar") { _, _ ->
                val t = texto.text.toString().trim()
                biblioteca.poner(p.copy(titulo = titulo.text.toString().trim().ifEmpty { p.titulo }, texto = t, textoPropio = p.textoPropio || t != p.texto))
                pintar()
            }.setNegativeButton("Cancelar", null)
        if (!p.delPanel) b.setNeutralButton("Borrar") { _, _ -> borrar(p) }
        b.show()
    }

    private fun ver(p: Pieza) {
        val video = VideoView(this).apply { setVideoPath(biblioteca.video(p).path); setOnPreparedListener { it.isLooping = true; it.start() } }
        val marco = FrameLayout(this).apply { setBackgroundColor(0xFF000000.toInt()); addView(video, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT, Gravity.CENTER)) }
        val d = android.app.Dialog(this, android.R.style.Theme_Black_NoTitleBar_Fullscreen)
        d.setContentView(marco)
        marco.contentDescription = "Toca para cerrar"
        marco.setOnClickListener { d.dismiss() }
        d.setOnDismissListener { video.stopPlayback() }
        d.show()
    }

    // ── Piezas de la pantalla ──
    private fun dp(n: Int) = (n * resources.displayMetrics.density).toInt()
    private fun columna() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
    private fun ancho(arriba: Int = 0, abajo: Int = 0) = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(arriba); bottomMargin = dp(abajo) }
    private fun avisar(texto: String) = runOnUiThread { Toast.makeText(this, texto, Toast.LENGTH_LONG).show() }

    private fun letra(texto: String, tamano: Float, fuerte: Boolean = false, color: Int = R.color.tinta) = TextView(this).apply {
        text = texto
        textSize = tamano
        setTextColor(getColor(color))
        setLineSpacing(0f, 1.1f)
        if (fuerte) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
    }

    private fun caja(color: Int, radio: Int, borde: Int? = null) = GradientDrawable().apply {
        setColor(getColor(color))
        cornerRadius = dp(radio).toFloat()
        if (borde != null) setStroke(dp(1), getColor(borde))
    }

    private fun boton(texto: String, fuerte: Boolean = false, alTocar: () -> Unit) = letra(texto, if (fuerte) 17f else 15f, true, if (fuerte) android.R.color.white else R.color.enlace).apply {
        gravity = Gravity.CENTER
        minHeight = dp(if (fuerte) 56 else 48)
        background = RippleDrawable(ColorStateList.valueOf(0x33888888), if (fuerte) caja(R.color.accion, 16) else null, caja(R.color.accion, 16))
        isClickable = true
        isFocusable = true
        accessibilityDelegate = object : View.AccessibilityDelegate() {
            override fun onInitializeAccessibilityNodeInfo(v: View, i: android.view.accessibility.AccessibilityNodeInfo) {
                super.onInitializeAccessibilityNodeInfo(v, i)
                i.className = "android.widget.Button"
            }
        }
        setOnClickListener { alTocar() }
    }

    private fun campo(nombre: String, valor: String, largo: Boolean) = EditText(this).apply {
        setText(valor)
        contentDescription = nombre
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or if (largo) InputType.TYPE_TEXT_FLAG_MULTI_LINE else 0
        if (largo) minLines = 4
    }

    private fun portada(p: Pieza, ancho: Int, alto: Int) = ImageView(this).apply {
        layoutParams = LinearLayout.LayoutParams(dp(ancho), dp(alto))
        scaleType = ImageView.ScaleType.CENTER_CROP
        setBackgroundColor(getColor(R.color.hueco))
        outlineProvider = object : ViewOutlineProvider() {
            override fun getOutline(v: View, o: Outline) = o.setRoundRect(0, 0, v.width, v.height, dp(if (ancho > 80) 12 else 8).toFloat())
        }
        clipToOutline = true
        aparte.execute { biblioteca.imagen(p)?.let { b -> runOnUiThread { setImageBitmap(b) } } }
    }

    private fun fecha(momento: Long): String {
        val dia = when {
            DateUtils.isToday(momento) -> "Hoy"
            DateUtils.isToday(momento - DateUtils.DAY_IN_MILLIS) -> "Mañana"
            DateUtils.isToday(momento + DateUtils.DAY_IN_MILLIS) -> "Ayer"
            else -> java.text.SimpleDateFormat("EEEE d 'de' MMMM", ESPANOL).format(momento).replaceFirstChar { it.uppercase() }
        }
        return "$dia, ${java.text.SimpleDateFormat("h:mm a", ESPANOL).format(momento)}"
    }

    companion object {
        private val ESPANOL = java.util.Locale.forLanguageTag("es-MX")
        private val TIKTOK = listOf("com.zhiliaoapp.musically", "com.ss.android.ugc.trill")
    }
}
