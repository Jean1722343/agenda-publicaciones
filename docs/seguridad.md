# Seguridad

## Dónde vive cada cosa

| Qué | Dónde | Quién lo lee |
|---|---|---|
| Permisos de tus redes | Parameter Store de AWS, cifrados | Solo la función |
| Datos de tu app de Google | Parameter Store, cifrados | La función y el panel |
| Llave de AWS del panel | `~/.aws/credentials` | Tu usuario de la computadora |
| Videos y textos | `datos/` y una cubeta privada de S3 | Tú |

El panel **escribe** los permisos de tus redes, pero no puede volver a leerlos. Tampoco puede tocar otra cosa de tu cuenta de AWS: su usuario solo alcanza los recursos de la agenda.

`datos/`, `agenda-aws.json` y los `.env` están en `.gitignore`. Si haces un *fork*, no los subas.

## El panel

Escucha solo en `127.0.0.1`, así que no se abre desde otro equipo. No tiene contraseña: quien use tu sesión de la computadora puede usarlo. Para que otra página de tu navegador no le dé órdenes, comprueba la dirección de cada petición y exige una cabecera que una web ajena no puede enviar.

No lo publiques en internet ni lo pongas detrás de un túnel: no está hecho para eso.

## Si se filtra algo

- **La llave de AWS**: `bash aws/desplegar.sh nueva-llave` en CloudShell. La anterior muere en el momento.
- **El token de Meta**: revócalo en el usuario del sistema y conecta de nuevo.
- **YouTube**: quita la app en <https://myaccount.google.com/permissions>.
- **La clave de Buffer**: bórrala en su configuración y crea otra.

## Avisar de un fallo

Si encuentras una vulnerabilidad, usa *Report a vulnerability* en la pestaña **Security** del repositorio en lugar de abrir un *issue*.
