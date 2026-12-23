# La app del celular

Una app de Android que guarda tus videos de TikTok con su descripción y te deja publicarlos con un botón.

## Cómo se usa

1. En el panel agenda el video con TikTok marcado. Llega solo a la app, por internet: al abrirla o en más o menos una hora.
2. A la hora de cada video la app te avisa. Toca **Publicar en TikTok**: se abre TikTok con el video cargado y la descripción copiada.
3. En TikTok: **Video → Siguiente**, pega la descripción y toca **Publicar**. Con el ayudante encendido, solo haces lo último.
4. Al volver, la app pregunta si salió. Lo que respondas aparece en el panel en unos minutos.

El panel tiene que estar abierto un rato después de agendar, lo que tarde en subir el video. Con datos móviles, la app espera a tener wifi o a que la abras, salvo que falten menos de tres horas.

También puedes guardar un video que ya esté en el celular: en la galería o en WhatsApp, **Compartir → Agenda**.

## El ayudante

Es opcional y lo enciendes tú en Configuración → Accesibilidad → Apps instaladas → **Agenda: llenar TikTok**. Avanza por las pantallas de TikTok, espera unos segundos en el editor para que cargue el sonido y escribe la descripción. Nunca toca el botón final: publicar es decisión tuya.

Android advierte que un servicio así puede ver la pantalla. Este solo recibe lo que pasa dentro de TikTok, solo trabaja durante los dos minutos siguientes a tocar **Publicar en TikTok**, y no guarda ni manda lo que ve. Reconoce los botones por su nombre en español y en inglés: si TikTok los cambia, dejará de avanzar y los tocarás tú.

## Instalarla

Necesitas el SDK de Android, Java 21 y la [depuración USB](https://developer.android.com/studio/debug/dev-options) encendida en el celular.

```bash
cd celular
./gradlew assembleRelease
adb install -r app/build/outputs/apk/release/app-release.apk
```

Después, una sola vez:

1. Abre la app: así crea su carpeta.
2. En el panel: **Cuentas → TikTok → Conectar** y escribe tu usuario.
3. Con el panel abierto y el celular conectado por USB, espera un minuto y vuelve a abrir la app. Queda emparejada y ya no necesita el cable.

Los permisos del celular vencen a los siete días y se renuevan solos mientras uses el panel. Si pasa una semana sin abrirlo, la app te pide conectar el cable una vez. Sin AWS también funciona, siempre por el cable. `python -m agenda celular` pasa los videos sin abrir el panel.

El APK va firmado con la llave de depuración de tu computadora: sirve para tu celular, no para Google Play. Desinstalar la app borra los videos que tenga guardados; en el panel siguen.
