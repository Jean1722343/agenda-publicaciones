package app.agenda.celular

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.ComponentName
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.text.SpannableString
import android.text.format.DateUtils
import android.text.style.ForegroundColorSpan
import android.util.LruCache
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowInsets
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import android.widget.VideoView
import java.text.SimpleDateFormat
import java.util.concurrent.Executors

/** La única pantalla: arriba el que toca, listo para publicar; abajo los que siguen y los que ya salieron. */
class Principal : Activity() {
    private lateinit var biblioteca: Biblioteca
    private lateinit var hoja: LinearLayout
    private lateinit var rollo: ScrollView
    private lateinit var barra: LinearLayout
    private val aparte = Executors.newSingleThreadExecutor()
    private val internet = Executors.newSingleThreadExecutor()
    private var elegida: String? = null
    private var enTikTok: String? = null  // el que se mandó a TikTok y falta saber si salió
    private var pintado: Any? = null      // lo que ya está en pantalla, para no redibujar bajo el dedo
    private var todosLosPublicados = false
    private val imagenes = object : LruCache<String, Bitmap>(48 shl 20) { override fun sizeOf(k: String, b: Bitmap) = b.byteCount }
    private var filtro: String? = null    // el @ que se está viendo; null son todas

    override fun onCreate(estado: Bundle?) {
        super.onCreate(estado)
        biblioteca = Biblioteca.de(this)
        enTikTok = getPreferences(MODE_PRIVATE).getString("en_tiktok", null)
        hoja = columna().apply { setPadding(dp(16), dp(10), dp(16), dp(24)) }
        rollo = ScrollView(this).apply { addView(hoja) }
        barra = columna().apply { setBackgroundColor(getColor(R.color.hoja)) }
        val raiz = columna().apply {
            addView(rollo, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
            addView(barra, ancho())
        }
        if (Build.VERSION.SDK_INT >= 30) raiz.setOnApplyWindowInsetsListener { v, i ->
            val b = i.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
            v.setPadding(b.left, b.top, b.right, 0)
            barra.setPadding(0, 0, 0, b.bottom)
            i
        } else raiz.fitsSystemWindows = true
        setContentView(raiz)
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
        Recordatorio.callarTodo(this)  // ya está aquí: que deje de sonar
        val cambio = Ayudante.recoger()
        cambio?.let { c -> biblioteca.pieza(c.id) }?.let { p ->
            val tiktok = tiktok() ?: return@let
            if (cambio.falla == null) mandar(p, tiktok) else confirmar(p, tiktok, cambio.falla)
        }
        aparte.execute {
            val nuevos = runCatching { biblioteca.recibir() }.getOrElse { avisar("No pude leer lo que mandó el panel"); 0 }
            contar(nuevos)
            Recordatorio.poner(this)
            runOnUiThread { pintar() }
            mirarBuzon()
        }
    }

    private fun contar(nuevos: Int) {
        if (nuevos > 0) avisar(if (nuevos == 1) "Llegó 1 publicación nueva" else "Llegaron $nuevos publicaciones nuevas")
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
        super.onDestroy()
    }

    private fun atender(orden: Intent) {
        if (orden.action == Intent.ACTION_SEND) {
            @Suppress("DEPRECATION") val uri = orden.getParcelableExtra<Uri>(Intent.EXTRA_STREAM) ?: return
            aparte.execute {
                val p = runCatching { biblioteca.agregar(uri) }.getOrNull()
                if (p == null) avisar("No se pudo guardar ese video")
                else runOnUiThread { elegida = p.id; filtro = null; pintar(); elegirCuenta(p) { editar(it) } }
            }
        } else orden.data?.lastPathSegment?.let { id ->
            elegida = id; filtro = null; pintar()
            if (orden.action == Recordatorio.PUBLICAR) biblioteca.pieza(id)?.takeIf { it.publicado == 0L }?.let(::publicar)
        }
    }

    // ── Publicar ──
    private fun tiktok() = TIKTOK.firstOrNull { packageManager.getLaunchIntentForPackage(it) != null }

    /** TikTok publica en la cuenta que tenga abierta. El ayudante la cambia; sin él, con varias se pregunta. */
    private fun publicar(p: Pieza) {
        val tiktok = tiktok() ?: return avisar("No encuentro TikTok en este celular")
        if (p.usuario.isNotEmpty() && ayudanteActivo()) {  // él lee qué cuenta está abierta y la cambia
            Ayudante.cambiar(p.id, p.usuario)
            avisar("Revisando que TikTok esté en @${p.usuario}")
            // Desde el inicio: si TikTok quedó a medio perfil o en su editor, el @ no se ve y no se podría comprobar.
            return startActivity(packageManager.getLaunchIntentForPackage(tiktok)!!.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK))
        }
        if (p.usuario.isEmpty() || biblioteca.cuentas().size < 2) return mandar(p, tiktok)
        confirmar(p, tiktok, "Esto es de ${p.cuenta}. Si tienes abierta otra cuenta, saldría ahí.")
    }

    private fun confirmar(p: Pieza, tiktok: String, motivo: String) {
        AlertDialog.Builder(this).setTitle("¿TikTok está en @${p.usuario}?")
            .setMessage("$motivo\n\nPara cambiar: en TikTok ve a Perfil, toca el nombre de arriba y elige @${p.usuario}. Luego vuelve aquí.")
            .setPositiveButton("Sí, publicar") { _, _ -> mandar(p, tiktok) }
            .setNegativeButton("Abrir TikTok") { _, _ -> startActivity(packageManager.getLaunchIntentForPackage(tiktok)) }
            .setNeutralButton("Cancelar", null).show()
    }

    /** Un video compartido desde la galería no trae cuenta. Con una sola no hay nada que elegir. */
    private fun elegirCuenta(p: Pieza, luego: (Pieza) -> Unit) {
        val cuentas = biblioteca.cuentas()
        fun poner(c: Cuenta) { val con = p.copy(cuenta = c.nombre, usuario = c.usuario, color = c.color); biblioteca.poner(con); pintar(); luego(con) }
        when (cuentas.size) {
            0 -> luego(p)
            1 -> poner(cuentas[0])
            else -> AlertDialog.Builder(this).setTitle("¿De qué cuenta es?").setCancelable(false)
                .setItems(cuentas.map { "${it.nombre} · @${it.usuario}" }.toTypedArray()) { _, i -> poner(cuentas[i]) }.show()
        }
    }

    private fun mandar(p: Pieza, tiktok: String) {
        val texto = p.texto + " "  // el espacio cierra la lista de sugerencias del último hashtag
        val uris = p.archivos.map { Uri.parse("content://app.agenda.celular.videos/$it") }
        getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Descripción", texto))
        val envio = Intent(if (uris.size > 1) Intent.ACTION_SEND_MULTIPLE else Intent.ACTION_SEND)
            .setType(if (p.imagenes.isEmpty()) "video/mp4" else "image/jpeg").setPackage(tiktok).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        if (uris.size > 1) envio.putParcelableArrayListExtra(Intent.EXTRA_STREAM, ArrayList(uris)) else envio.putExtra(Intent.EXTRA_STREAM, uris[0])
        envio.clipData = ClipData.newRawUri("", uris[0]).apply { uris.drop(1).forEach { addItem(ClipData.Item(it)) } }
        recordar(p.id)
        if (ayudanteActivo()) Ayudante.encargar(texto, p.imagenes.isNotEmpty())
        else avisar(if (p.imagenes.isEmpty()) "Toca Video, luego Siguiente, y pega la descripción" else "Toca Foto y pega la descripción")
        runCatching { startActivity(envio) }.onFailure { recordar(null); avisar("TikTok no aceptó el archivo") }
    }

    private fun recordar(id: String?) {
        enTikTok = id
        getPreferences(MODE_PRIVATE).edit().putString("en_tiktok", id).apply()
    }

    private fun marcar(p: Pieza, momento: Long) {
        biblioteca.poner(p.copy(publicado = momento, devuelta = momento == 0L && p.delPanel))
        Recordatorio.poner(this)
        mirarBuzon()
        elegida = null
        pintar()
        rollo.scrollTo(0, 0)
    }

    private fun ayudanteActivo() = Ayudante.conectado && ayudanteEncendido()

    private fun ayudanteEncendido() = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)
        .orEmpty().split(':').any { ComponentName.unflattenFromString(it) == ComponentName(this, Ayudante::class.java) }

    // ── Pantalla ──
    private fun pintar() {
        val todas = biblioteca.todas()
        val cuentas = biblioteca.cuentas()
        if (cuentas.none { it.usuario == filtro }) filtro = null
        val estado = listOf(todas, filtro, elegida, enTikTok, biblioteca.vencido, ayudanteActivo(), ayudanteEncendido(), todosLosPublicados, System.currentTimeMillis() / 60_000)
        if (estado == pintado) return
        pintado = estado

        val (salieron, faltan) = todas.filter { filtro == null || it.usuario == filtro }.partition { it.publicado > 0 }
        val orden = faltan.sortedBy { if (it.cuando > 0) it.cuando else Long.MAX_VALUE }
        val actual = orden.find { it.id == elegida } ?: orden.firstOrNull()
        hoja.removeAllViews()
        hoja.addView(encabezado(cuentas, faltan.size))
        if (cuentas.size > 1) hoja.addView(filtros(cuentas, todas.filter { it.publicado == 0L }), ancho(arriba = 12))
        if (biblioteca.vencido) hoja.addView(aviso("Conecta el cable una vez", "Hace una semana que no se abre el panel. Ábrelo y conecta el celular para volver a recibir lo que agendes."), ancho(arriba = 14))
        if (actual != null) hoja.addView(elQueToca(actual, cuentas.size > 1 && filtro == null), ancho(arriba = 14))
        else hoja.addView(if (todas.isEmpty()) aviso("Aquí van tus publicaciones", "Lo que agendes en el panel llega solo por internet. La primera vez, conecta el cable con el panel abierto. También puedes compartir un video desde tu galería y elegir Agenda.")
            else aviso("Todo publicado", "Lo próximo que agendes en el panel llega aquí solo."), ancho(arriba = 14))
        if (actual != null && !ayudanteActivo()) hoja.addView(ofrecerAyudante(), ancho(arriba = 16))

        // El calendario: un renglón por día, como la cuadrícula del perfil.
        if (orden.size > 1) orden.groupBy { if (it.cuando > 0) dia(it.cuando) else "Sin hora" }.forEach { (dia, suyos) ->
            cuadricula(dia, suyos, actual) { elegida = it.id; pintar(); rollo.smoothScrollTo(0, 0) }
        }
        if (salieron.isNotEmpty()) {
            val recientes = salieron.sortedByDescending { it.publicado }
            cuadricula("Publicados", if (todosLosPublicados) recientes else recientes.take(columnas()), null, ::opcionesDePublicado)
            if (!todosLosPublicados && salieron.size > columnas())
                hoja.addView(boton("Ver los ${salieron.size} publicados") { todosLosPublicados = true; pintar() }, ancho(arriba = 8))
        }
        pintarBarra(actual)
    }

    private fun encabezado(cuentas: List<Cuenta>, faltan: Int) = fila().apply {
        val c = cuentas.find { it.usuario == filtro } ?: cuentas.singleOrNull()
        if (c != null) addView(circulo(c.nombre, tono(c.color), 48))
        addView(columna().apply {
            if (c != null) setPadding(dp(12), 0, 0, 0)
            addView(letra(c?.nombre ?: if (cuentas.isEmpty()) "Agenda" else "Todas las cuentas", 22f, true, renglones = 1))
            val cuantos = when (faltan) { 0 -> "nada por publicar"; 1 -> "falta 1 publicación"; else -> "faltan $faltan publicaciones" }
            addView(letra(if (c != null) "@${c.usuario} · $cuantos" else cuantos.replaceFirstChar { it.uppercase() }, 14f, color = R.color.suave, renglones = 2))
        }, reparte())
        addView(dibujo(R.drawable.campana, R.color.tinta).apply {
            setPadding(dp(12), dp(12), dp(12), dp(12))
            background = alTocar(null, 24)
            contentDescription = "Cómo avisar"
            comoBoton()
            setOnClickListener { elegirAviso() }
        }, LinearLayout.LayoutParams(dp(48), dp(48)))
    }

    /** Como alarma o como un aviso cualquiera. */
    private fun elegirAviso() {
        val falta = !Recordatorio.pantallaCompleta(this)
        AlertDialog.Builder(this).setTitle("A la hora de publicar")
            .setSingleChoiceItems(arrayOf("Suena como alarma, también en silencio", "Aviso normal"), if (Recordatorio.comoAlarma(this)) 0 else 1) { _, cual -> Recordatorio.elegir(this, cual == 0) }
            .setPositiveButton("Listo", null)
            .setNeutralButton(if (falta) "Permitir pantalla completa" else "Probar") { _, _ ->
                if (falta) startActivity(Intent(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT, Uri.parse("package:$packageName")))
                else biblioteca.todas().filter { it.publicado == 0L }.minByOrNull { it.cuando }?.let { Recordatorio.probar(this, it) }
            }.show()
    }

    /** Las cuentas en fila. La elegida lleva anillo; el número dice cuántas publicaciones le faltan. */
    private fun filtros(cuentas: List<Cuenta>, faltan: List<Pieza>) = HorizontalScrollView(this).apply {
        isHorizontalScrollBarEnabled = false
        addView(LinearLayout(context).apply {
            fun una(nombre: String, usuario: String?, cuantos: Int, color: Int) = addView(columna().apply {
                gravity = Gravity.CENTER_HORIZONTAL
                setPadding(dp(4), dp(6), dp(4), dp(6))
                background = alTocar(null, 14)
                addView(FrameLayout(context).apply {
                    addView(circulo(nombre, color, 60, filtro == usuario), FrameLayout.LayoutParams(dp(60), dp(60), Gravity.CENTER))
                    if (cuantos > 0) addView(letra("$cuantos", 12f, true, android.R.color.white).apply {
                        gravity = Gravity.CENTER
                        minWidth = dp(22); minHeight = dp(22)
                        setPadding(dp(6), 0, dp(6), 0)
                        background = caja(R.color.accion, 11, R.color.fondo).apply { setStroke(dp(2), getColor(R.color.fondo)) }
                    }, FrameLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT, Gravity.BOTTOM or Gravity.END))
                }, LinearLayout.LayoutParams(dp(66), dp(62)))
                addView(letra(nombre, 13f, filtro == usuario, if (filtro == usuario) R.color.tinta else R.color.suave, renglones = 2).apply { gravity = Gravity.CENTER_HORIZONTAL }, ancho(arriba = 4))
                contentDescription = "$nombre, faltan $cuantos"
                isSelected = filtro == usuario
                comoBoton()
                setOnClickListener { filtro = usuario; elegida = null; pintar() }
            }, LinearLayout.LayoutParams(dp(84), WRAP_CONTENT))
            una("Todas", null, faltan.size, getColor(R.color.neutro))
            cuentas.forEach { c -> una(c.nombre, c.usuario, faltan.count { it.usuario == c.usuario }, tono(c.color)) }
        })
    }

    /** Lo que sigue, en grande: se toca para verlo. Abajo, lo que va a decir. */
    private fun elQueToca(p: Pieza, conCuenta: Boolean) = columna().apply {
        val m = resources.displayMetrics
        addView(FrameLayout(context).apply {
            setBackgroundColor(getColor(R.color.hueco))
            redondear(24)
            addView(portada(p, false), FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
            addView((if (p.imagenes.size > 1) letra("1/${p.imagenes.size}", 15f, true, android.R.color.white).apply { gravity = Gravity.CENTER } else dibujo(R.drawable.ver, android.R.color.white).apply {
                setPadding(dp(12), dp(12), dp(12), dp(12))
            }).apply {
                background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(0x99000000.toInt()) }
            }, FrameLayout.LayoutParams(dp(48), dp(48), Gravity.TOP or Gravity.END).apply { setMargins(0, dp(12), dp(12), 0) })
            foreground = alTocar(null, 24)
            contentDescription = "Ver ${p.titulo}"
            comoBoton()
            setOnClickListener { ver(p) }
        }, LinearLayout.LayoutParams(MATCH_PARENT, minOf(((m.widthPixels - dp(32)) * 1.16f).toInt(), (m.heightPixels * .47f).toInt()).coerceAtLeast(dp(240))))
        if (conCuenta && p.usuario.isNotEmpty()) addView(fila().apply {
            addView(circulo(p.cuenta.ifEmpty { p.usuario }, tono(p.color), 26))
            addView(letra("@${p.usuario}", 15f, true, renglones = 1).apply { setPadding(dp(8), 0, 0, 0) })
        }, ancho(arriba = 14))
        addView(letra(p.titulo, 24f, true, renglones = 3), ancho(arriba = if (conCuenta) 6 else 14))
        if (p.cuando > 0) addView(letra(cuandoToca(p.cuando), 15f, true, if (p.cuando < System.currentTimeMillis()) R.color.atrasado else R.color.suave), ancho(arriba = 2))
        addView(letra(conHashtags(p.texto), 16f, renglones = 6), ancho(arriba = 10))
        addView(LinearLayout(context).apply {
            addView(boton("Editar texto", Tono.SUAVE, R.drawable.editar) { editar(p) }, reparte())
            addView(boton("Ya lo publiqué", Tono.SUAVE, R.drawable.hecho) { marcar(p, System.currentTimeMillis()) }, reparte().apply { marginStart = dp(10) })
        }, ancho(arriba = 14))
    }

    private fun conHashtags(texto: String): CharSequence {
        if (texto.isBlank()) return "Sin descripción"
        val limpio = texto.trim().replace(Regex("\\n{2,}"), "\n")
        return SpannableString(limpio).apply {
            Regex("#[\\p{L}\\p{N}_]+").findAll(limpio).forEach { setSpan(ForegroundColorSpan(getColor(R.color.enlace)), it.range.first, it.range.last + 1, 0) }
        }
    }

    private fun columnas() = maxOf(3, resources.configuration.screenWidthDp / 150)

    private fun cuadricula(nombre: String, piezas: List<Pieza>, actual: Pieza?, toque: (Pieza) -> Unit) {
        hoja.addView(letra(nombre, 18f, true).apply { if (Build.VERSION.SDK_INT >= 28) isAccessibilityHeading = true }, ancho(arriba = 28, abajo = 10))
        val varias = filtro == null && biblioteca.cuentas().size > 1
        piezas.chunked(columnas()).forEachIndexed { i, renglon ->
            hoja.addView(LinearLayout(this).apply {
                isBaselineAligned = false
                repeat(columnas()) { n ->
                    val p = renglon.getOrNull(n)
                    addView(if (p == null) View(context) else casilla(p, p.id == actual?.id, varias, toque), reparte().apply { if (n > 0) marginStart = dp(10) })
                }
            }, ancho(arriba = if (i == 0) 0 else 14))
        }
    }

    private fun casilla(p: Pieza, puesta: Boolean, conCuenta: Boolean, toque: (Pieza) -> Unit) = columna().apply {
        addView(FrameLayout(context).apply {
            redondear(14)
            addView(portada(p, true), FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
            if (conCuenta && p.usuario.isNotEmpty()) addView(circulo(p.cuenta.ifEmpty { p.usuario }, tono(p.color), 28),
                FrameLayout.LayoutParams(dp(28), dp(28), Gravity.TOP or Gravity.START).apply { setMargins(dp(6), dp(6), 0, 0) })
            foreground = alTocar(if (puesta) GradientDrawable().apply { cornerRadius = dp(14).toFloat(); setStroke(dp(3), getColor(R.color.enlace)) } else null, 14)
        }, LinearLayout.LayoutParams(MATCH_PARENT, dp(146)))
        val momento = if (p.publicado > 0) p.publicado else p.cuando
        if (momento > 0) addView(letra(if (p.publicado > 0) dia(momento) else hora(momento), 14f, true, if (p.publicado == 0L && momento < System.currentTimeMillis()) R.color.atrasado else R.color.tinta, renglones = 1), ancho(arriba = 7))
        addView(letra(p.titulo, 13f, color = R.color.suave, renglones = 2), ancho(arriba = 1))
        isSelected = puesta
        comoBoton()
        setOnClickListener { toque(p) }
    }

    /** Siempre a la mano: publicar o, al volver de TikTok, decir si salió. La app no puede saberlo sola. */
    private fun pintarBarra(actual: Pieza?) {
        barra.removeAllViews()
        val enviado = enTikTok?.let { id -> biblioteca.pieza(id) }?.takeIf { it.publicado == 0L }
        if (enviado == null && actual == null) return
        barra.addView(View(this).apply { setBackgroundColor(getColor(R.color.linea)) }, LinearLayout.LayoutParams(MATCH_PARENT, 1))
        barra.addView(columna().apply {
            setPadding(dp(16), dp(10), dp(16), dp(10))
            if (enviado != null) {
                addView(letra("¿Ya se publicó «${enviado.titulo}»?", 16f, true, renglones = 2))
                addView(LinearLayout(context).apply {
                    addView(boton("Todavía no", Tono.SUAVE) { recordar(null); pintar() }, reparte())
                    addView(boton("Sí, ya salió", Tono.FUERTE) { recordar(null); marcar(enviado, System.currentTimeMillis()) }, reparte().apply { marginStart = dp(10) })
                    gravity = Gravity.CENTER_VERTICAL
                }, ancho(arriba = 10))
            } else if (actual != null)
                addView(boton(if (actual.usuario.isEmpty()) "Publicar en TikTok" else "Publicar en @${actual.usuario}", Tono.FUERTE) { publicar(actual) }, ancho())
        })
    }

    private fun aviso(titulo: String, texto: String) = columna().apply {
        background = caja(R.color.hoja, 20)
        setPadding(dp(20), dp(20), dp(20), dp(20))
        addView(letra(titulo, 20f, true))
        addView(letra(texto, 15f, color = R.color.suave), ancho(arriba = 6))
    }

    private fun ofrecerAyudante() = columna().apply {
        val trabado = ayudanteEncendido()
        background = caja(R.color.hoja, 20)
        setPadding(dp(18), dp(16), dp(18), dp(16))
        addView(letra(if (trabado) "El ayudante se desconectó" else "Que se llene solo", 17f, true))
        addView(letra(if (trabado) "Pasa a veces al actualizar la app. Apágalo y vuelve a encenderlo en Accesibilidad." else "El ayudante cambia a la cuenta correcta, avanza en TikTok y pega la descripción por ti. Tú solo tocas el último botón.", 15f, color = R.color.suave), ancho(arriba = 4))
        addView(boton(if (trabado) "Reconectar ayudante" else "Activar ayudante", Tono.SUAVE) {
            AlertDialog.Builder(this@Principal).setTitle(if (trabado) "Reconectar el ayudante" else "Activar el ayudante")
                .setMessage("En la pantalla que sigue, entra a «Installed apps» (Apps instaladas), elige «Agenda: llenar TikTok» y ${if (trabado) "apágalo y enciéndelo" else "enciéndelo"}.\n\nAndroid avisa que podrá ver la pantalla. Solo lo hace dentro de TikTok, durante los dos minutos siguientes a tocar «Publicar», y no guarda ni manda lo que ve. Lo puedes apagar ahí mismo cuando quieras.")
                .setPositiveButton("Ir a Accesibilidad") { _, _ -> startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
                .setNegativeButton("Ahora no", null).show()
        }, ancho(arriba = 12))
    }

    private fun opcionesDePublicado(p: Pieza) {
        AlertDialog.Builder(this).setTitle(p.titulo)
            .setItems(arrayOf("Ver", "Devolver a pendientes", "Borrar del celular")) { _, cual ->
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
        if (p.imagenes.isNotEmpty()) return verImagenes(p)
        val video = VideoView(this).apply { setVideoPath(biblioteca.video(p).path); setOnPreparedListener { it.isLooping = true; it.start() } }
        val marco = FrameLayout(this).apply { setBackgroundColor(0xFF000000.toInt()); addView(video, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT, Gravity.CENTER)) }
        val d = android.app.Dialog(this, android.R.style.Theme_Black_NoTitleBar_Fullscreen)
        d.setContentView(marco)
        marco.contentDescription = "Toca para cerrar"
        marco.setOnClickListener { d.dismiss() }
        d.setOnDismissListener { video.stopPlayback() }
        d.show()
    }

    /** Las imágenes en su orden, una debajo de otra. */
    private fun verImagenes(p: Pieza) {
        val d = android.app.Dialog(this, android.R.style.Theme_Black_NoTitleBar_Fullscreen)
        val lista = columna()
        val ancho = resources.displayMetrics.widthPixels
        aparte.execute {
            biblioteca.archivos(p).mapNotNull { biblioteca.reducida(it, ancho) }.let { fotos ->
                runOnUiThread {
                    fotos.forEachIndexed { i, b ->
                        lista.addView(android.widget.ImageView(this).apply {
                            setImageBitmap(b); adjustViewBounds = true
                            contentDescription = "Imagen ${i + 1} de ${fotos.size}. Toca para cerrar"
                            setOnClickListener { d.dismiss() }
                        }, ancho(abajo = 8))
                    }
                }
            }
        }
        d.setContentView(ScrollView(this).apply { setBackgroundColor(0xFF000000.toInt()); addView(lista) })
        d.show()
    }

    // ── Lo demás ──
    private fun avisar(texto: String) = runOnUiThread { Toast.makeText(this, texto, Toast.LENGTH_LONG).show() }

    private fun campo(nombre: String, valor: String, largo: Boolean) = EditText(this).apply {
        setText(valor)
        contentDescription = nombre
        textSize = 16f
        background = caja(R.color.hueco, 12, R.color.linea)
        setPadding(dp(14), dp(12), dp(14), dp(12))
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or if (largo) InputType.TYPE_TEXT_FLAG_MULTI_LINE else 0
        if (largo) { minLines = 5; gravity = Gravity.TOP }
    }

    private fun portada(p: Pieza, chica: Boolean) = Portada(this).apply {
        setBackgroundColor(getColor(R.color.hueco))
        val clave = "${p.id}$chica"
        imagenes[clave]?.let { setImageBitmap(it); return@apply }
        aparte.execute {
            biblioteca.imagen(p, chica)?.let { b ->
                imagenes.put(clave, b)
                runOnUiThread { alpha = 0f; setImageBitmap(b); animate().alpha(1f).duration = 180 }
            }
        }
    }

    private fun hora(momento: Long): String = SimpleDateFormat("h:mm a", ESPANOL).format(momento)

    private fun dia(momento: Long) = when {
        DateUtils.isToday(momento) -> "Hoy"
        DateUtils.isToday(momento - DateUtils.DAY_IN_MILLIS) -> "Mañana"
        DateUtils.isToday(momento + DateUtils.DAY_IN_MILLIS) -> "Ayer"
        else -> SimpleDateFormat("EEEE d 'de' MMMM", ESPANOL).format(momento).replaceFirstChar { it.uppercase() }
    }

    /** «Hoy, 7:30 p.m. · en 5 h» o, si ya pasó, que toca publicarlo. */
    private fun cuandoToca(momento: Long): String {
        val minutos = (momento - System.currentTimeMillis()) / 60_000
        val base = "${dia(momento)}, ${hora(momento)}"
        return when {
            minutos < 0 -> "Ya toca · $base"
            minutos < 60 -> "$base · en ${maxOf(1, minutos)} min"
            DateUtils.isToday(momento) -> "$base · en ${minutos / 60} h"
            else -> base
        }
    }

    companion object {
        private val ESPANOL = java.util.Locale.forLanguageTag("es-MX")
        private val TIKTOK = listOf("com.zhiliaoapp.musically", "com.ss.android.ugc.trill")
    }
}
