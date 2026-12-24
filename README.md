# Agenda Publicaciones

Un panel en tu computadora para programar videos, imágenes y carruseles en **Instagram, Facebook, YouTube y TikTok**, con varias cuentas a la vez. Tú eliges qué sale, las redes y la hora. Instagram, Facebook y YouTube se publican solos, aunque tu computadora esté apagada; los de TikTok llegan a tu celular y los publicas con un botón.

![Inicio: el video que sigue, los que vienen después y hasta qué día tiene videos cada cuenta](docs/inicio.png)

## Qué hace

- **Varias cuentas, cada una aparte.** Eliges una a la izquierda y todo el panel enseña solo lo suyo y toma su color; en «Todas» las ves juntas.
- **Sabes cuándo te faltan videos.** Inicio dice qué sale después y hasta qué día tiene contenido cada cuenta.
- **Vista previa** de cómo queda en cada red antes de agendar.
- **Una hora por red**: Instagram a las 7, YouTube a las 9 y TikTok mañana, con el mismo video.
- **Un texto por red**, si el general no te sirve en alguna.
- **Nunca publica dos veces.** Si una red no contesta, no adivina: te avisa para que lo revises.
- **Te escribe un correo** cuando algo no sale.
- **Sin mensualidades ni servicios de terceros**: corre en tu computadora y en tu cuenta de AWS, y cuesta [centavos al mes](docs/costos.md).

| Calendario de todas las cuentas | Crear, con la vista previa al lado |
|---|---|
| ![Calendario del mes con tres cuentas](docs/calendario.png) | ![Formulario para crear una publicación](docs/crear.png) |

Cada pantalla se explica en la [guía del panel](docs/panel.md).

## Cómo funciona

[![Arquitectura en AWS: del panel a S3 y EventBridge Scheduler, que despierta a Lambda para publicar en Instagram, Facebook y YouTube](docs/diagramas/arquitectura.svg)](docs/arquitectura.md)

Instagram, Facebook y YouTube van por sus API oficiales, con permisos que puedes retirar cuando quieras. Los videos de TikTok pasan a una [app para Android](docs/celular.md) y los publicas tú desde ahí. Ninguna contraseña pasa por el panel. El detalle está en [arquitectura](docs/arquitectura.md).

## Pruébalo sin configurar nada

Necesitas Python 3.10 o más nuevo.

```bash
git clone https://github.com/Jean1722343/agenda-publicaciones.git
cd agenda-publicaciones
python -m pip install -r requirements.txt
python -m pruebas.demo
```

Abre <http://127.0.0.1:4341>. Las cuentas son inventadas y no se publica nada.

## Úsalo de verdad

1. **[Instala la parte de AWS](docs/instalacion.md)**: un comando en CloudShell, unos minutos.
2. **[Conecta tus redes](docs/conectar-cuentas.md)**: es lo que más tarda, y se hace una vez.
3. Abre el panel con `iniciar.bat` en Windows, o con `python -m agenda`.

¿Tienes muchos videos listos? Pon junto a cada `video.mp4` un `video.json` con `{"titulo": "…", "texto": "…"}` y mételos de golpe, uno por día:

```bash
python -m agenda importar CARPETA --cuenta mi-cuenta --desde 2027-01-10 --hora 19:00
```

Entran como borradores: no sale nada hasta que pulses **Agendar**.

## Lo que debes saber antes

- **TikTok lo publicas tú, con un botón.** Su API no aprueba apps hechas para subir videos a las cuentas de uno mismo. Por eso el panel le pasa cada video a la app de tu celular, que te avisa a su hora y llena TikTok por ti. [Más detalle](docs/arquitectura.md#tiktok).
- **Instagram tiene que ser cuenta profesional** (creador o empresa) y estar ligada a una página de Facebook.
- **Videos**: MP4 de hasta 1 GB. En Instagram y Facebook salen como reels.
- **Imágenes y carruseles**: JPG o PNG. Hasta 10 en Instagram y Facebook, 35 en TikTok. YouTube solo recibe video.
- **Facebook e Instagram exigen una app de Meta publicada** para que todos vean lo que sube. Mientras siga «sin publicar», un video puede salir y verlo solo tú. [Cómo se publica](docs/conectar-cuentas.md#publica-la-app).
- **Estado del proyecto**: probado con cuentas reales en las cuatro redes en diciembre de 2026. Además tiene pruebas automáticas con AWS y las redes simuladas. Empieza con un video que no te importe.

## Documentación

| | |
|---|---|
| [Guía del panel](docs/panel.md) | Qué hace cada pantalla y qué significa cada estado |
| [Instalación](docs/instalacion.md) | Montar AWS, conectar el panel, actualizar y desinstalar |
| [Conectar cuentas](docs/conectar-cuentas.md) | Meta, YouTube y TikTok, paso a paso |
| [La app del celular](docs/celular.md) | Instalarla, emparejarla y publicar en TikTok |
| [Arquitectura](docs/arquitectura.md) | Diagramas, cómo está hecho y por qué así |
| [Costos](docs/costos.md) | Qué se paga y cuánto |
| [Seguridad](docs/seguridad.md) | Dónde vive cada credencial y qué hacer si se filtra |
| [Privacidad](docs/privacidad.md) | Qué datos usa y con quién se comparten |

## Desarrollo

```bash
python -m unittest discover -s pruebas -t .
```

```text
agenda/          el panel local: servidor con la biblioteca estándar de Python y web sin librerías
aws/             la plantilla de CloudFormation, el instalador y la función que publica
pruebas/         pruebas y demo
docs/            documentación; los diagramas se dibujan con docs/diagramas/dibujar.py
```

## Licencia

[MIT](LICENSE)
