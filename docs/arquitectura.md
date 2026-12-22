# Arquitectura

![Arquitectura en AWS, con los ocho pasos de una publicación](diagramas/arquitectura.svg)

| Servicio | Para qué | Por qué ese |
|---|---|---|
| **S3** | Los videos en espera, sus textos y el estado de cada red | Barato, y su escritura condicional sirve de candado |
| **EventBridge Scheduler** | Un aviso por publicación y red | Sale a la hora exacta y no cobra por esperar |
| **Lambda** | La función que publica | Solo existe el rato que tarda en subir el video |
| **Parameter Store** | Los permisos de cada red, cifrados | Gratis en su nivel estándar |
| **SNS** | El correo cuando algo no sale | No hay que montar un servidor de correo |
| **CloudWatch** | Registros de 14 días y una alarma si la función se cae | Viene con Lambda |
| **Budgets** | Un correo si el gasto pasa de la mitad del límite | Evita sorpresas |

Todo se crea con una sola plantilla de CloudFormation, [`aws/plantilla.yaml`](../aws/plantilla.yaml).

## El recorrido de una publicación

1. El panel guarda el video y sus datos en `datos/`, en tu computadora. Eso es un **borrador**.
2. Al agendar, sube a S3 el video y un JSON, y crea **un aviso por red** en EventBridge Scheduler.
3. A la hora, el aviso despierta a la función `agenda-publicar` con tres datos: qué publicación, qué red y qué hora.
4. La función compara esa hora con la del JSON. Si no coinciden, es que la moviste o la cancelaste, y no hace nada.
5. Reserva la red escribiendo `estado/<id>/<red>.json`, publica y anota ahí el resultado.
6. El panel lee esos estados y los pinta. Cuando el video salió en todas las redes, se borra de S3.

La copia de tu computadora manda; S3 solo tiene lo que está agendado.

Ese es el camino de Instagram, Facebook y YouTube. TikTok tiene otro.

## TikTok

![Los cinco pasos para programar en TikTok Studio](diagramas/tiktok.svg)

Los servicios que programan en TikTok, como Buffer, son apps que TikTok auditó: guardan el video en su servidor y, a la hora, llaman a la API. Esa puerta está cerrada para una herramienta personal: las [normas de la API](https://developers.tiktok.com/doc/content-sharing-guidelines/) no aceptan utilidades para subir a cuentas propias, y lo que publica una app sin auditar queda en privado.

Lo que sí tiene cualquier cuenta de creador es el programador de **TikTok Studio**. El panel lo usa así:

1. Al agendar, la publicación queda en espera. `reparto.py` revisa cada minuto cuáles están a menos de diez días.
2. Abre un Chrome con el perfil de esa cuenta y **comprueba el usuario** antes de subir nada.
3. Sube el video, escribe el texto, pone la etiqueta de IA si toca y elige día y hora. Cada dato se vuelve a leer; si uno no coincide, se detiene.
4. Pulsa «Programar» una sola vez y espera a que TikTok cambie de página. Sin esa confirmación queda como `dudosa`.

A partir de ahí el video está en los servidores de TikTok, con el estado `en_red`. El panel no vuelve a preguntar si salió. Si algo falla, deja una captura de la pantalla en `datos/capturas/`.

TikTok enseña formularios distintos según la cuenta: `tiktok.py` entiende el selector de fecha con campos y el que estrenó en diciembre de 2026, con botones. Las pruebas cubren los dos.

El riesgo es doble: un cambio de diseño en TikTok Studio puede obligar a ajustar `tiktok.py`, y al ser una automatización no aprobada, TikTok podría limitar la cuenta.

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
  publicando --> en_red: TikTok la programó
  publicando --> dudosa: sin respuesta clara
  error --> programada: reintentar
  dudosa --> programada: revisaste y no salió
  dudosa --> publicada: revisaste y sí salió
  publicada --> [*]
  en_red --> [*]
```

| Estado | Significa |
|---|---|
| `procesando` | La función la tomó; todavía no se publica |
| `publicando` | Se envió la orden de publicar |
| `publicada` | La red lo confirmó |
| `error` | No salió. Se puede reintentar sin riesgo |
| `dudosa` | Pudo salir. Hay que mirarla |
| `en_red` | TikTok la tiene programada y la publica por su cuenta |

## Las piezas

| Archivo | Qué hace |
|---|---|
| `agenda/modelo.py` | Qué es una cuenta y una publicación, y los límites de cada red |
| `agenda/almacen.py` | Los archivos de `datos/` |
| `agenda/nube.py` | Todo lo que el panel hace en AWS |
| `agenda/conexiones.py` | Los pasos para conectar Meta y Google |
| `agenda/tiktok.py` | Llenar el formulario de TikTok Studio |
| `agenda/navegador.py` | Manejar Chrome por su protocolo DevTools |
| `agenda/reparto.py` | Decidir cuándo se entrega cada video a TikTok |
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
  tiktok.json                  cómo va cada entrega a TikTok
  navegador/<cuenta>/          la sesión de TikTok de cada cuenta
  capturas/                    la pantalla de TikTok cuando algo falló

S3                             solo lo agendado
  publicaciones/<id>.json      lo escribe el panel
  videos/<id>.mp4              se borra cuando ya salió en todas
  estado/<id>/<red>.json       cómo le fue a cada red

Parameter Store
  /agenda/…                    los permisos de cada cuenta, cifrados
```

## Decisiones

- **API oficiales donde se puede.** Solo TikTok usa el navegador, y desde tu computadora: una sesión abierta en un servidor es más frágil y más fácil de bloquear.
- **Un aviso por red**, no un proceso que revise cada minuto: sale a la hora exacta y no se paga nada mientras espera.
- **Sin base de datos.** Los estados son archivos pequeños en S3.

## Agregar una red

1. En `redes.py`, escribe una función que reciba `(trabajo, credencial)`, llame a `trabajo.antes_de_publicar()` justo antes del paso sin vuelta atrás y devuelva `{"id", "enlace"}`. Agrégala a `PUBLICAR` y a `COMPROBAR`.
2. En `modelo.py`, ponla en `REDES` con su límite de texto.
3. En `conexiones.py` y `web/cuentas.js`, el paso para conectarla.
4. Agrega su prueba en `pruebas/test_funcion.py`.
