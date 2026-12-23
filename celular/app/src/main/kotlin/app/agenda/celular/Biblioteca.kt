package app.agenda.celular

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.media.MediaMetadataRetriever
import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** Un video con su descripción. `cuando` y `publicado` son milisegundos; 0 significa que no tiene. */
data class Pieza(
    val id: String,
    val titulo: String,
    val texto: String,
    val archivo: String,
    val cuando: Long = 0,
    val publicado: Long = 0,
    val delPanel: Boolean = false,
    val textoPropio: Boolean = false,  // lo corrigió en el celular: el panel ya no se lo cambia
    val devuelta: Boolean = false,     // se marcó publicada por error y el panel todavía no lo sabe
    val cuenta: String = "",         // el nombre que le pusiste en el panel
    val usuario: String = "",        // el @ de TikTok donde debe salir
    val color: String = "",
)

/** Una cuenta de TikTok del panel. */
data class Cuenta(val usuario: String, val nombre: String, val color: String)

/**
 * Lo que hay guardado en el celular. La lista del panel llega por internet (`Buzon`) o por el cable, que la
 * deja en `entrada.json`, y se junta con lo que ya había. `reporte.json` es la respuesta para el panel.
 */
class Biblioteca private constructor(private val contexto: Context) {
    val carpeta: File = contexto.getExternalFilesDir(null)!!
    private val indice = File(contexto.filesDir, "biblioteca.json")
    private val buzon = File(contexto.filesDir, "buzon.json")
    private val reporte = File(carpeta, "reporte.json")
    private val notas = contexto.getSharedPreferences("buzon", Context.MODE_PRIVATE)

    @Synchronized
    fun todas(): List<Pieza> {
        if (!indice.exists()) return emptyList()
        val lista = JSONArray(indice.readText())
        return List(lista.length()) { leer(lista.getJSONObject(it)) }
    }

    fun pieza(id: String) = todas().find { it.id == id }
    /** Las que han mandado videos, por orden de nombre. */
    fun cuentas() = todas().filter { it.usuario.isNotEmpty() }.sortedBy { it.publicado > 0 }
        .map { Cuenta(it.usuario, it.cuenta.ifEmpty { it.usuario }, it.color) }.distinctBy { it.usuario }.sortedBy { it.nombre.lowercase() }

    fun video(p: Pieza) = File(carpeta, p.archivo)

    @Synchronized
    fun poner(p: Pieza) = escribir(todas().filter { it.id != p.id } + p)

    @Synchronized
    fun quitar(p: Pieza) {
        video(p).delete()
        portada(p).delete()
        escribir(todas().filter { it.id != p.id })
    }

    /** Junta lo que dejó el panel por el cable. */
    @Synchronized
    fun recibir(): Int {
        val entrada = File(carpeta, "entrada.json")
        if (!entrada.exists()) return 0
        val nuevos = juntar(JSONObject(entrada.readText()))
        entrada.delete()
        return nuevos
    }

    /** Una lista más vieja que la última no cuenta: puede traer algo que ya se canceló. */
    fun vigente(lista: JSONObject) = lista.optLong("hecha") >= notas.getLong("hecha", 0)

    /** Nunca toca lo ya publicado ni un texto corregido en el celular. */
    @Synchronized
    fun juntar(entrada: JSONObject): Int {
        if (!vigente(entrada)) return 0
        notas.edit().putLong("hecha", entrada.optLong("hecha")).apply()
        if (entrada.has("siguiente")) {
            guardar(buzon, JSONObject().put("siguiente", entrada.getString("siguiente")).put("reporte", entrada.getString("reporte")).toString())
            vencido = false
        }
        val lista = entrada.getJSONArray("piezas")
        val llegan = List(lista.length()) { leer(lista.getJSONObject(it)).copy(delPanel = true) }
        val antes = todas().associateBy { it.id }
        val juntas = llegan.filter { video(it).exists() }.map { nueva ->
            val vieja = antes[nueva.id] ?: return@map nueva
            if (vieja.publicado > 0) vieja
            else nueva.copy(texto = if (vieja.textoPropio) vieja.texto else nueva.texto, textoPropio = vieja.textoPropio)
        }
        val ids = llegan.map { it.id }.toSet()
        // Lo del panel que ya no viene se canceló allá; lo publicado y lo agregado aquí se queda.
        val (quedan, sobran) = antes.values.filter { it.id !in ids }.partition { !it.delPanel || it.publicado > 0 || it.devuelta }
        sobran.forEach { video(it).delete(); portada(it).delete() }
        escribir(quedan + juntas)
        return juntas.count { it.id !in antes }
    }

    /** Copia un video que llegó por «Compartir». */
    fun agregar(uri: Uri): Pieza {
        val id = "c" + System.currentTimeMillis()
        val p = Pieza(id, "Video nuevo", "", "$id.mp4")
        val parte = File(carpeta, "$id.parte")
        try {
            contexto.contentResolver.openInputStream(uri)!!.use { de -> parte.outputStream().use { de.copyTo(it, 1 shl 20) } }
            check(parte.length() > 0 && parte.renameTo(video(p)))
        } finally {
            parte.delete()
        }
        poner(p)
        return p
    }

    // ── La respuesta para el panel ──
    fun enlaces() = if (buzon.exists()) JSONObject(buzon.readText()) else null

    /** Los enlaces duran siete días. Si el panel no se abrió en ese tiempo, hace falta el cable una vez. */
    var vencido: Boolean
        get() = notas.getBoolean("vencido", false)
        set(v) = notas.edit().putBoolean("vencido", v).apply()

    /** Lo que falta contestar, o null si el panel ya lo sabe. */
    @Synchronized
    fun reporte(): String? {
        anotarReporte(todas())
        return reporte.readText().takeIf { it != notas.getString("reportado", null) }
    }

    fun reportado(texto: String) = notas.edit().putString("reportado", texto).apply()

    private fun anotarReporte(piezas: List<Pieza>) {
        // Un cero le dice al panel que esa no se publicó.
        val hechas = piezas.filter { it.delPanel && (it.publicado > 0 || it.devuelta) }.associate { it.id to it.publicado / 1000 }
        val nuevo = JSONObject().put("tengo", JSONArray(carpeta.list { _, n -> n.endsWith(".mp4") }!!.sorted())).put("publicados", JSONObject(hechas))
        val antes = if (reporte.exists()) JSONObject(reporte.readText()).apply { remove("momento") }.toString() else null
        if (nuevo.toString() != antes) guardar(reporte, nuevo.put("momento", System.currentTimeMillis()).toString())
    }

    fun portada(p: Pieza) = File(contexto.cacheDir, "${p.id}-g.jpg")

    /** El fotograma del segundo uno. Tarda, así que se llama fuera del hilo de la pantalla. */
    fun imagen(p: Pieza, chica: Boolean): Bitmap? {
        val guardada = portada(p)
        if (!guardada.exists()) {
            val lector = MediaMetadataRetriever()
            try {
                lector.setDataSource(video(p).path)
                val cuadro = lector.getScaledFrameAtTime(1_000_000, MediaMetadataRetriever.OPTION_CLOSEST_SYNC, 720, 1280) ?: return null
                guardada.outputStream().use { cuadro.compress(Bitmap.CompressFormat.JPEG, 88, it) }
            } catch (_: RuntimeException) {
                return null
            } finally {
                lector.release()
            }
        }
        return BitmapFactory.decodeFile(guardada.path, BitmapFactory.Options().apply { inSampleSize = if (chica) 2 else 1 })
    }

    private fun escribir(piezas: List<Pieza>) {
        guardar(indice, JSONArray(piezas.map(::anotar)).toString())
        anotarReporte(piezas)
    }

    /** Escribe aparte y renombra, para no dejar nunca un archivo a medias. */
    private fun guardar(destino: File, texto: String) {
        val parte = File(destino.path + ".parte")
        parte.writeText(texto)
        check(parte.renameTo(destino))
    }

    private fun anotar(p: Pieza) = JSONObject()
        .put("id", p.id).put("titulo", p.titulo).put("texto", p.texto).put("archivo", p.archivo)
        .put("cuando", p.cuando).put("publicado", p.publicado).put("delPanel", p.delPanel).put("textoPropio", p.textoPropio).put("devuelta", p.devuelta)
        .put("cuenta", p.cuenta).put("usuario", p.usuario).put("color", p.color)

    private fun leer(o: JSONObject) = Pieza(
        o.getString("id"), o.getString("titulo"), o.getString("texto"), File(o.getString("archivo")).name,
        o.optLong("cuando"), o.optLong("publicado"), o.optBoolean("delPanel"), o.optBoolean("textoPropio"), o.optBoolean("devuelta"),
        o.optString("cuenta"), o.optString("usuario"), o.optString("color"),
    )

    companion object {
        @Volatile private var unica: Biblioteca? = null

        /** Una sola para toda la app: la pantalla y el `Cartero` escriben los mismos archivos. */
        @Synchronized
        fun de(contexto: Context) = unica ?: Biblioteca(contexto.applicationContext).also { unica = it }
    }
}
