package app.agenda.celular

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.net.Uri
import android.os.Build

/**
 * Avisa a la hora de cada publicación. Como alarma suena y vibra hasta que la persona contesta, un minuto
 * como mucho, también con el celular en silencio; si prefiere un aviso normal, lo elige en la campana.
 */
class Recordatorio : BroadcastReceiver() {
    override fun onReceive(contexto: Context, orden: Intent) {
        val p = orden.data?.lastPathSegment?.let { Biblioteca.de(contexto).pieza(it) }
        if (p == null) return poner(contexto)  // se reinició el celular o se actualizó la app
        when (orden.action) {
            CALLAR -> if (sigue(contexto, p)) avisar(contexto, p, ESPERA)
            LUEGO -> luego(contexto, p)
            else -> if (p.publicado == 0L) avisar(contexto, p, if (comoAlarma(contexto)) ALARMA else NORMAL)
        }
    }

    companion object {
        private const val ALARMA = "alarma"
        private const val NORMAL = "publicar"
        private const val ESPERA = "espera"
        private const val CALLAR = "callar"
        private const val LUEGO = "luego"
        const val PUBLICAR = "publicar"
        const val SUENA = 60_000L
        private val VIBRA = longArrayOf(0, 700, 400, 700, 900)

        private fun ajustes(c: Context) = c.getSharedPreferences("ajustes", Context.MODE_PRIVATE)
        fun comoAlarma(c: Context) = ajustes(c).getBoolean("alarma", true)
        fun elegir(c: Context, alarma: Boolean) = ajustes(c).edit().putBoolean("alarma", alarma).apply()

        private fun avisos(c: Context) = c.getSystemService(NotificationManager::class.java)
        private fun sigue(c: Context, p: Pieza) = avisos(c).activeNotifications.any { it.id == p.id.hashCode() }

        /** Android 14 en adelante puede negar la pantalla completa; el aviso con sonido sale igual. */
        fun pantallaCompleta(c: Context) = Build.VERSION.SDK_INT < 34 || avisos(c).canUseFullScreenIntent()

        fun callarTodo(c: Context) = avisos(c).cancelAll()

        fun luego(c: Context, p: Pieza) {
            avisos(c).cancel(p.id.hashCode())
            programar(c, System.currentTimeMillis() + 10 * 60_000, orden(c, p, "otra"))
        }

        /** Para oírla cuando se elige. */
        fun probar(c: Context, p: Pieza) = avisar(c, p, if (comoAlarma(c)) ALARMA else NORMAL)

        fun abrir(c: Context, p: Pieza, accion: String? = null) =
            Intent(accion, Uri.parse("agenda://pieza/${p.id}"), c, Principal::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

        private fun orden(c: Context, p: Pieza, accion: String?) = PendingIntent.getBroadcast(
            c, 0, Intent(accion, Uri.parse("agenda://pieza/${p.id}"), c, Recordatorio::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

        private fun avisar(c: Context, p: Pieza, canal: String) {
            val avisos = avisos(c)
            avisos.createNotificationChannels(listOf(
                NotificationChannel(ALARMA, "Hora de publicar, como alarma", NotificationManager.IMPORTANCE_HIGH).apply {
                    setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM), AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build())
                    enableVibration(true)
                    vibrationPattern = VIBRA
                    lockscreenVisibility = Notification.VISIBILITY_PUBLIC
                },
                NotificationChannel(NORMAL, "Hora de publicar", NotificationManager.IMPORTANCE_HIGH),
                NotificationChannel(ESPERA, "Pendiente de publicar, sin sonido", NotificationManager.IMPORTANCE_LOW)))
            fun ir(i: Intent) = PendingIntent.getActivity(c, 0, i, PendingIntent.FLAG_IMMUTABLE)
            fun accion(texto: String, que: PendingIntent) = Notification.Action.Builder(Icon.createWithResource(c, R.drawable.aviso), texto, que).build()
            val aviso = Notification.Builder(c, canal)
                .setSmallIcon(R.drawable.aviso).setColor(c.tono(p.color))
                .setContentTitle(if (p.usuario.isEmpty()) "Hora de publicar en TikTok" else "Hora de publicar en @${p.usuario}").setContentText(p.titulo)
                .setCategory(if (canal == ALARMA) Notification.CATEGORY_ALARM else Notification.CATEGORY_REMINDER)
                .setContentIntent(ir(abrir(c, p))).setAutoCancel(true)
                .addAction(accion("Publicar", ir(abrir(c, p, PUBLICAR)))).addAction(accion("En 10 min", orden(c, p, LUEGO)))
            runCatching { Biblioteca.de(c).imagen(p, true) }.getOrNull()?.let { aviso.setLargeIcon(it) }
            if (canal == ALARMA) aviso.addAction(accion("Callar", orden(c, p, CALLAR)))
                .setFullScreenIntent(ir(Intent(null, Uri.parse("agenda://pieza/${p.id}"), c, Alarma::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_NO_USER_ACTION)), true)
            if (canal == ESPERA) avisos.cancel(p.id.hashCode())  // corta el sonido y deja el aviso callado
            avisos.notify(p.id.hashCode(), aviso.build().apply { if (canal == ALARMA) flags = flags or Notification.FLAG_INSISTENT })
            if (canal == ALARMA) programar(c, System.currentTimeMillis() + SUENA, orden(c, p, CALLAR))
        }

        /** A la hora exacta, aunque el celular esté dormido. */
        private fun programar(c: Context, cuando: Long, que: PendingIntent) {
            val reloj = c.getSystemService(AlarmManager::class.java)
            if (Build.VERSION.SDK_INT < 31 || reloj.canScheduleExactAlarms()) reloj.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, cuando, que)
            else reloj.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, cuando, que)
        }

        fun poner(c: Context) {
            for (p in Biblioteca.de(c).todas()) {
                if (p.publicado == 0L && p.cuando > System.currentTimeMillis()) programar(c, p.cuando, orden(c, p, null))
                else c.getSystemService(AlarmManager::class.java).cancel(orden(c, p, null))
            }
        }
    }
}
