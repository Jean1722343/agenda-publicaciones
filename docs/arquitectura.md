# Arquitectura

![Arquitectura en AWS, con los ocho pasos de una publicación](diagramas/arquitectura.svg)

| Servicio | Para qué | Por qué ese |
|---|---|---|
| **S3** | Los videos e imágenes en espera, sus textos y el estado de cada red | Barato, y su escritura condicional sirve de candado |
| **EventBridge Scheduler** | Un aviso por publicación y red | Sale a la hora exacta y no cobra por esperar |
| **Lambda** | La función que publica | Solo existe el rato que tarda en subir el video |
| **Parameter Store** | Los permisos de cada red, cifrados | Gratis en su nivel estándar |
| **SNS** | El correo cuando algo no sale | No hay que montar un servidor de correo |
| **CloudWatch** | Registros de 14 días y una alarma si la función se cae | Viene con Lambda |
| **Budgets** | Un correo si el gasto pasa de la mitad del límite | Evita sorpresas |

Todo se crea con una sola plantilla de CloudFormation, [`aws/plantilla.yaml`](../aws/plantilla.yaml).

## El recorrido de una publicación

1. El panel guarda el video o las imágenes y sus datos en `datos/`, en tu computadora. Eso es un **borrador**.
2. Al agendar, sube a S3 los archivos y un JSON, y crea **un aviso por red** en EventBridge Scheduler.
3. A la hora, el aviso despierta a la función `agenda-publicar` con tres datos: qué publicación, qué red y qué hora.
4. La función compara esa hora con la del JSON. Si no coinciden, es que la moviste o la cancelaste, y no hace nada.
5. Reserva la red escribiendo `estado/<id>/<red>.json`, publica y anota ahí el resultado.
6. El panel lee esos estados y los pinta. Cuando el video salió en todas las redes, se borra de S3.

La copia de tu computadora manda; S3 solo tiene lo que está agendado.

Ese es el camino de Instagram, Facebook y YouTube. TikTok tiene otro.

## TikTok

TikTok no abre su API a una herramienta personal: sus [normas](https://developers.tiktok.com/doc/content-sharing-guidelines/) no aceptan utilidades para subir a cuentas propias, y lo que publica una app sin auditar queda en privado. Por eso el último paso lo da la persona, desde la app de TikTok de su celular. Lo demás es automático:

1. Al agendar, `celular.py` sube el video a `celular/` de la misma cubeta y deja ahí una lista con un enlace firmado para cada video que falta.
2. La [app del celular](celular.md) lee la lista al abrirse y cada hora, baja lo nuevo y contesta con un reporte de lo que tiene y lo que ya se publicó.
3. Al leer ese reporte, el panel borra de S3 los videos que llegaron y apunta los publicados.

No despierta a la función ni crea avisos: solo son archivos en S3, y cada video está ahí el rato que tarda en bajar. Con el cable USB conectado pasan directo y ni siquiera se suben.

La app no tiene llaves de AWS. Los enlaces solo sirven para leer esa lista y esos videos y para escribir el reporte, y vencen a los siete días. El panel los renueva a diario mientras se usa; si pasa una semana sin abrirse, hay que conectar el cable una vez.

## Por qué no publica dos veces

Es el fallo más caro de un programa así, y AWS puede entregar un mismo aviso más de una vez.

- **La reserva es atómica.** Se escribe con `If-None-Match: *`: si dos ejecuciones llegan juntas, S3 solo deja pasar a una.
- **Se separa lo seguro de lo dudoso.** Justo antes del paso que publica, la función anota `publicando`. Un fallo anterior a ese punto se reintenta hasta tres veces; uno posterior sin respuesta clara se marca `dudosa` y lo decides tú.
- **Una ejecución cortada no se repite.** Si se queda en `publicando`, el panel la enseña como «revisar» a los dieciséis minutos.

```mermaid
stateDiagram-v2
  direction LR
  [*] --> borrador
  borrador --> programada: agendar
  programada --> borrador: no publicar
  programada --> procesando: llega la hora
  procesando --> publicando: justo antes de publicar
  procesando --> error: falló antes, tras 3 intentos
  publicando --> publicada: la red confirma
  publicando --> dudosa: sin respuesta clara
  error --> programada: reintentar
  dudosa --> programada: revisaste y no salió
  dudosa --> publicada: revisaste y sí salió
  publicada --> [*]
```

| Estado | Significa |
|---|---|
| `procesando` | La función la tomó; todavía no se publica |
| `publicando` | Se envió la orden de publicar |
| `publicada` | La red lo confirmó |
| `error` | No salió. Se puede reintentar sin riesgo |
| `dudosa` | Pudo salir. Hay que mirarla |

Los de TikTok son otros, porque lo publica la persona: `por_enviar` (va para el celular), `en_la_app` (ya llegó), `te_toca` (pasó su hora) y `publicada`.

## Las piezas

| Archivo | Qué hace |
|---|---|
| `agenda/modelo.py` | Qué es una cuenta y una publicación, y los límites de cada red |
| `agenda/almacen.py` | Los archivos de `datos/` |
| `agenda/nube.py` | Todo lo que el panel hace en AWS |
| `agenda/conexiones.py` | Los pasos para conectar Meta y Google |
| `agenda/celular.py` | Pasar los videos de TikTok a la app, por AWS o por el cable |
| `celular/` | La app para Android |
| `agenda/agenda.py` | Las acciones: agendar, cancelar, reintentar |
| `agenda/servidor.py` | El servidor local |
| `agenda/web/` | La interfaz |
| `aws/funcion/publicar.py` | La función: reserva, reintentos y avisos |
| `aws/funcion/redes.py` | Cómo se publica en cada red |
| `aws/plantilla.yaml` | Los recursos de AWS |

## Dónde se guarda cada cosa

```text
datos/                         en tu computadora, fuera de Git
  cuentas.json                 las cuentas y el usuario de cada red
  publicaciones/<id>.json      borradores y publicaciones
  videos/                      los MP4
  imagenes/                    las imágenes, ya en JPG
  tiktok.json                  lo que ya publicaste en TikTok
  celular.json                 lo último que contó la app

S3                             solo lo agendado
  publicaciones/<id>.json      lo escribe el panel
  videos/<id>.mp4              se borra cuando ya salió en todas
  videos/<id>/<archivo>.jpg    lo mismo, cuando son imágenes
  estado/<id>/<red>.json       cómo le fue a cada red
  celular/                     lista, reporte y videos de TikTok que van en camino

Parameter Store
  /agenda/…                    los permisos de cada cuenta, cifrados
```

## Decisiones

- **Solo API oficiales.** Donde no hay una para uso personal, como en TikTok, publica la persona.
- **Un aviso por red**, no un proceso que revise cada minuto: sale a la hora exacta y no se paga nada mientras espera.
- **Sin base de datos.** Los estados son archivos pequeños en S3.

## Agregar una red

1. En `redes.py`, escribe una función que reciba `(trabajo, credencial)`, llame a `trabajo.antes_de_publicar()` justo antes del paso sin vuelta atrás y devuelva `{"id", "enlace"}`. Agrégala a `PUBLICAR` y a `COMPROBAR`.
2. En `modelo.py`, ponla en `REDES` con su límite de texto.
3. En `conexiones.py` y `web/cuentas.js`, el paso para conectarla.
4. Agrega su prueba en `pruebas/test_funcion.py`.
