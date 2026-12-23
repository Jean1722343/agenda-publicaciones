package app.agenda.celular

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.net.Uri

/** Avisa a la hora de cada video. Android puede atrasarlo unos minutos para cuidar la batería. */
class Recordatorio : BroadcastReceiver() {
    override fun onReceive(contexto: Context, orden: Intent) {
        val p = orden.data?.lastPathSegment?.let { Biblioteca.de(contexto).pieza(it) }
        if (p == null) return poner(contexto)  // se reinició el celular o se actualizó la app
        if (p.publicado > 0) return
        val avisos = contexto.getSystemService(NotificationManager::class.java)
        avisos.createNotificationChannel(NotificationChannel(CANAL, "Hora de publicar", NotificationManager.IMPORTANCE_HIGH))
        val abrir = PendingIntent.getActivity(
            contexto, 0, Intent(contexto, Principal::class.java).setData(orden.data), PendingIntent.FLAG_IMMUTABLE)
        avisos.notify(p.id.hashCode(), Notification.Builder(contexto, CANAL)
            .setSmallIcon(R.drawable.aviso).setContentTitle(if (p.usuario.isEmpty()) "Hora de publicar en TikTok" else "Hora de publicar en @${p.usuario}").setContentText(p.titulo)
            .setContentIntent(abrir).setAutoCancel(true).build())
    }

    companion object {
        private const val CANAL = "publicar"

        fun poner(contexto: Context) {
            val reloj = contexto.getSystemService(AlarmManager::class.java)
            for (p in Biblioteca.de(contexto).todas()) {
                val aviso = PendingIntent.getBroadcast(
                    contexto, 0, Intent(contexto, Recordatorio::class.java).setData(Uri.parse("agenda://pieza/${p.id}")),
                    PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
                if (p.publicado == 0L && p.cuando > System.currentTimeMillis())
                    reloj.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, p.cuando, aviso)
                else reloj.cancel(aviso)
            }
        }
    }
}
