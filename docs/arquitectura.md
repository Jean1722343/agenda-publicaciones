# Arquitectura

## El recorrido de una publicación

1. El panel guarda el video y sus datos en `datos/`, en tu computadora. Eso es un **borrador**.
2. Al agendar, sube a S3 el video y un JSON, y crea **un aviso por red** en EventBridge Scheduler.
3. A la hora, el aviso despierta a la función `agenda-publicar` con tres datos: qué publicación, qué red y qué hora.
4. La función compara esa hora con la del JSON. Si no coinciden, es que la moviste o la cancelaste, y no hace nada.
5. Reserva la red escribiendo `estado/<id>/<red>.json`, publica y anota ahí el resultado.
6. El panel lee esos estados y los pinta. Cuando el video salió en todas las redes, se borra de S3.

La copia de tu computadora manda; S3 solo tiene lo que está agendado.

## Por qué no publica dos veces

Es el fallo más caro de un programa así, y AWS puede entregar un mismo aviso más de una vez.

- **La reserva es atómica.** Se escribe con `If-None-Match: *`: si dos ejecuciones llegan juntas, S3 solo deja pasar a una.
- **Se separa lo seguro de lo dudoso.** Justo antes del paso que publica, la función anota `publicando`. Un fallo anterior a ese punto se reintenta hasta tres veces; uno posterior sin respuesta clara se marca `dudosa` y lo decides tú.
- **Una ejecución cortada no se repite.** Si se queda en `publicando`, el panel la enseña como «revisar» a los dieciséis minutos.

| Estado | Significa |
|---|---|
| `procesando` | La función la tomó; todavía no se publica |
| `publicando` | Se envió la orden de publicar |
| `publicada` | La red lo confirmó |
| `error` | No salió. Se puede reintentar sin riesgo |
| `dudosa` | Pudo salir. Hay que mirarla |

## Las piezas

| Archivo | Qué hace |
|---|---|
| `agenda/modelo.py` | Qué es una cuenta y una publicación, y los límites de cada red |
| `agenda/almacen.py` | Los archivos de `datos/` |
| `agenda/nube.py` | Todo lo que el panel hace en AWS |
| `agenda/conexiones.py` | Los pasos para conectar Meta, Google y Buffer |
| `agenda/agenda.py` | Las acciones: agendar, cancelar, reintentar |
| `agenda/servidor.py` | El servidor local |
| `agenda/web/` | La interfaz |
| `aws/funcion/publicar.py` | La función: reserva, reintentos y avisos |
| `aws/funcion/redes.py` | Cómo se publica en cada red |
| `aws/plantilla.yaml` | Los recursos de AWS |

## Decisiones

- **API oficiales, no un navegador automatizado.** Mantener sesiones abiertas en un servidor se rompe con cada cambio de la página, y las redes lo bloquean.
- **Un aviso por red**, no un proceso que revise cada minuto: sale a la hora exacta y no se paga nada mientras espera.
- **Sin base de datos.** Los estados son archivos pequeños en S3.
- **TikTok por Buffer.** Las normas de TikTok descartan las apps internas para subir a cuentas propias, y lo que publica una app sin auditar queda en privado.

## Agregar una red

1. En `redes.py`, escribe una función que reciba `(trabajo, credencial)`, llame a `trabajo.antes_de_publicar()` justo antes del paso sin vuelta atrás y devuelva `{"id", "enlace"}`. Agrégala a `PUBLICAR` y a `COMPROBAR`.
2. En `modelo.py`, ponla en `REDES` con su límite de texto.
3. En `conexiones.py` y `app.js`, el paso para conectarla.
4. Agrega su prueba en `pruebas/test_funcion.py`.
