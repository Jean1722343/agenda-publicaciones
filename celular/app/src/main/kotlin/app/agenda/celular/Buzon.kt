package app.agenda.celular

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.net.ConnectivityManager
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/**
 * El camino por internet. El panel deja en su almacén de AWS una lista y los archivos que faltan; aquí se bajan
 * y se contesta qué llegó y qué se publicó. La app no guarda llaves: solo enlaces que vencen a los siete días
 * y que se renuevan con cada lista. El primero llega por el cable.
 */
object Buzon {
    /** Devuelve cuántas publicaciones llegaron. Con `callado` no gasta datos móviles en lo que no urge. */
    @Synchronized
    fun pasar(contexto: Context, callado: Boolean = false): Int {
        val b = Biblioteca.de(contexto)
        var nuevos = b.recibir()
        val enlaces = b.enlaces() ?: return nuevos
        val conexion = abrir(enlaces.getString("siguiente"))
        try {
            when (conexion.responseCode) {
                200 -> {
                    val lista = JSONObject(conexion.inputStream.bufferedReader().use { it.readText() })
                    if (b.vigente(lista)) {
                        bajar(contexto, b, lista, callado)
                        nuevos += b.juntar(lista)
                    }
                }
                404 -> Unit  // el panel todavía no deja nada
                403 -> { b.vencido = true; return nuevos }
                else -> throw IOException("AWS respondió ${conexion.responseCode}")
            }
        } finally {
            conexion.disconnect()
        }
        b.vencido = false
        contestar(b)
        return nuevos
    }

    private fun bajar(contexto: Context, b: Biblioteca, lista: JSONObject, callado: Boolean) {
        val conDatos = contexto.getSystemService(ConnectivityManager::class.java).isActiveNetworkMetered
        val piezas = lista.getJSONArray("piezas")
        for (i in 0 until piezas.length()) {
            val p = piezas.getJSONObject(i)
            if (callado && conDatos && p.getLong("cuando") > System.currentTimeMillis() + 3 * 3600_000) continue
            val imagenes = p.optJSONArray("imagenes")
            if (imagenes == null) bajarUno(b, p) else for (n in 0 until imagenes.length()) bajarUno(b, imagenes.getJSONObject(n))
        }
    }

    private fun bajarUno(b: Biblioteca, a: JSONObject) {
        val destino = File(b.carpeta, File(a.getString("archivo")).name)
        val total = a.getLong("bytes")
        if (!a.has("url") || destino.length() == total) return
        val parte = File(destino.path + ".baja")
        val conexion = abrir(a.getString("url"))
        try {
            if (conexion.responseCode != 200) return
            conexion.inputStream.use { de -> parte.outputStream().use { de.copyTo(it, 1 shl 16) } }
            if (parte.length() == total) parte.renameTo(destino)
        } finally {
            conexion.disconnect()
            parte.delete()
        }
    }

    private fun contestar(b: Biblioteca) {
        val reporte = b.reporte() ?: return
        val conexion = abrir((b.enlaces() ?: return).getString("reporte"))
        try {
            conexion.requestMethod = "PUT"
            conexion.doOutput = true
            conexion.outputStream.use { it.write(reporte.toByteArray()) }
            if (conexion.responseCode == 200) b.reportado(reporte)
        } finally {
            conexion.disconnect()
        }
    }

    private fun abrir(direccion: String): HttpURLConnection {
        val url = URL(direccion)
        require(url.protocol == "https" && url.host.endsWith(".amazonaws.com")) { "Ese enlace no es de AWS" }
        return (url.openConnection() as HttpURLConnection).apply {
            connectTimeout = 15_000
            readTimeout = 30_000
            instanceFollowRedirects = false
            useCaches = false
        }
    }
}

/** Mira el buzón cada hora aunque la app esté cerrada. Android elige el momento para cuidar la batería. */
class Cartero : JobService() {
    override fun onStartJob(trabajo: JobParameters): Boolean {
        thread {
            runCatching { Buzon.pasar(this, callado = true) }
            runCatching { Recordatorio.poner(this) }
            jobFinished(trabajo, false)
        }
        return true
    }

    override fun onStopJob(trabajo: JobParameters) = false  // en una hora vuelve a intentarlo

    companion object {
        fun poner(contexto: Context) {
            val agenda = contexto.getSystemService(JobScheduler::class.java)
            if (agenda.getPendingJob(1) != null) return
            agenda.schedule(JobInfo.Builder(1, ComponentName(contexto, Cartero::class.java))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPeriodic(3600_000).setPersisted(true).build())
        }
    }
}
