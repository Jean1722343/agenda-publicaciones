package app.agenda.celular

import android.content.ContentProvider
import android.content.ContentValues
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import java.io.File
import java.io.FileNotFoundException

/** Presta a TikTok un video o las imágenes de un carrusel, solo para leer y solo lo que se le comparte. */
class Videos : ContentProvider() {
    override fun onCreate() = true

    private fun archivo(uri: Uri): File {
        val nombre = uri.lastPathSegment.orEmpty()
        val f = File(context!!.getExternalFilesDir(null), nombre)
        if (!Regex("[\\w-]+\\.(mp4|jpg)").matches(nombre) || !f.exists()) throw FileNotFoundException(nombre)
        return f
    }

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        if (mode != "r") throw SecurityException("Solo lectura")
        return ParcelFileDescriptor.open(archivo(uri), ParcelFileDescriptor.MODE_READ_ONLY)
    }

    override fun query(uri: Uri, columnas: Array<String>?, s: String?, a: Array<String>?, o: String?): Cursor {
        val f = archivo(uri)
        val pedidas = (columnas ?: arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE))
        val fila = pedidas.map { c ->
            when (c) {
                OpenableColumns.DISPLAY_NAME -> f.name
                OpenableColumns.SIZE -> f.length()
                "mime_type" -> getType(uri)
                else -> null
            }
        }
        return MatrixCursor(pedidas).apply { addRow(fila) }
    }

    override fun getType(uri: Uri) = if (uri.lastPathSegment.orEmpty().endsWith(".jpg")) "image/jpeg" else "video/mp4"
    override fun insert(uri: Uri, v: ContentValues?) = null
    override fun delete(uri: Uri, s: String?, a: Array<String>?) = 0
    override fun update(uri: Uri, v: ContentValues?, s: String?, a: Array<String>?) = 0
}
