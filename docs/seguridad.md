# Seguridad

![Quién puede leer cada credencial: el panel escribe los permisos y solo la función los lee](diagramas/seguridad.svg)

## Dónde vive cada cosa

| Qué | Dónde | Quién lo lee |
|---|---|---|
| Permisos de tus redes | Parameter Store de AWS, cifrados | Solo la función |
| Datos de tu app de Google | Parameter Store, cifrados | La función y el panel |
| Llave de AWS del panel | `~/.aws/credentials` | Tu usuario de la computadora |
| Enlaces del celular | Dentro de la app, vencen a los siete días | Tu celular |
| Videos, imágenes y textos | `datos/` y una cubeta privada de S3 | Tú |

El panel **escribe** los permisos de tus redes, pero no puede volver a leerlos. Tampoco puede tocar otra cosa de tu cuenta de AWS: su usuario solo alcanza los recursos de la agenda.

La app del celular **no tiene llaves de AWS ni tu sesión de TikTok**. Sus enlaces solo alcanzan los videos de TikTok pendientes y el reporte de lo publicado.

`datos/`, `agenda-aws.json` y los `.env` están en `.gitignore`. Si haces un *fork*, no los subas.

## El panel

Escucha solo en `127.0.0.1`, así que no se abre desde otro equipo. No tiene contraseña: quien use tu sesión de la computadora puede usarlo. Para que otra página de tu navegador no le dé órdenes, comprueba la dirección de cada petición y exige una cabecera que una web ajena no puede enviar.

No lo publiques en internet ni lo pongas detrás de un túnel: no está hecho para eso.

## Si se filtra algo

- **La llave de AWS**: `bash aws/desplegar.sh nueva-llave` en CloudShell. La anterior muere en el momento.
- **El token de Meta**: revócalo en el usuario del sistema y conecta de nuevo.
- **YouTube**: quita la app en <https://myaccount.google.com/permissions>.
- **Perdiste el celular**: cambia la llave de AWS como arriba; los enlaces de la app mueren con ella.

## Avisar de un fallo

Si encuentras una vulnerabilidad, usa *Report a vulnerability* en la pestaña **Security** del repositorio en lugar de abrir un *issue*.
