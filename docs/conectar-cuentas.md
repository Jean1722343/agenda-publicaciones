# Conectar las redes de una cuenta

Primero crea la cuenta en **Cuentas → Crear cuenta** y luego pulsa **Conectar** en cada red. Nunca se te pide una contraseña. Las consolas de Meta y Google cambian de aspecto a menudo: si un botón se llama distinto, busca el concepto.

## Instagram y Facebook

Se conectan juntos, con un solo token que no caduca.

**Antes**: el Instagram tiene que ser profesional (creador o empresa) y estar ligado a la página de Facebook de esa cuenta. Se liga en la configuración de la página, en *Cuentas vinculadas*.

**La app y el token** (una vez para todas tus cuentas):

1. En <https://developers.facebook.com/apps> crea una app ligada a tu portafolio comercial. Agrega los casos de uso para administrar páginas y para publicar en Instagram **con inicio de sesión de Facebook**.
2. En <https://business.facebook.com/settings> agrega a ese portafolio tus páginas y sus Instagram.
3. En **Usuarios → Usuarios del sistema** crea uno y asígnale la app, las páginas y los Instagram con control total.
4. Pulsa **Generar token**, elige la app, caducidad **Nunca** y estos permisos:
   `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `business_management`, `instagram_basic`, `instagram_content_publish`.

<a id="publica-la-app"></a>
**Publica la app.** Mientras diga «Sin publicar» (*Unpublished*), lo que sube puede verlo solo quien tiene un rol en ella. En *App settings → Basic* pon la dirección de una política de privacidad ([la de este proyecto](privacidad.md) sirve de base para la tuya), guarda y pulsa **Publish**.

**Compruébalo**: después del primer video, abre su enlace en una ventana de incógnito. Si ahí no se ve, tus seguidores tampoco lo ven, aunque a ti sí te aparezca.

**En el panel**: Conectar → pega el token → elige la página. Para la siguiente cuenta usa el mismo token y elige otra página.

## YouTube

**La app de Google** (una vez para todos tus canales):

1. En <https://console.cloud.google.com> crea un proyecto y activa **YouTube Data API v3**.
2. En **Google Auth Platform** elige usuarios externos, pon tu correo y **publica la app** para que quede «En producción».
   **No la dejes en «Prueba»**: ahí el permiso caduca a los siete días y tus videos dejan de salir.
3. En **Clientes** crea uno de tipo **App de escritorio** y copia su ID y su secreto.

**En el panel**: Conectar → pega el ID y el secreto (solo la primera vez) → inicia sesión con el canal. Google avisará que no verificó la app: es la tuya, entra en *Configuración avanzada* y continúa. Al volver, revisa que el nombre del canal sea el correcto.

## TikTok

No necesita AWS. La cuenta tiene que ser de creador o de empresa, que son las que pueden programar desde la web.

1. En el panel: Conectar → **Abrir TikTok**. Se abre un Chrome aparte, solo para esa cuenta.
2. Inicia sesión ahí con el TikTok correcto.
3. Cierra esa ventana, vuelve al panel y pulsa **Ya entré y la cerré**. Revisa que el usuario sea el que esperabas.

Repite con cada cuenta: cada una guarda su sesión en su propio perfil. Si TikTok la cierra, el panel te lo dice y la abres otra vez.

**Para no depender del panel abierto**, crea la tarea de Windows que revisa cada hora si hay algo que entregar:

```bash
python -m agenda tiktok --cada-hora
python -m agenda tiktok --quitar      # para quitarla
```

La computadora tiene que encenderse alguna vez entre diez días antes de la publicación y media hora antes. Cuando el panel diga **lista en TikTok**, ya puedes apagarla.

Para cambiar o cancelar algo que ya está listo en TikTok, hazlo en TikTok Studio → Publicaciones.

## Comprobar

El botón **Comprobar** prueba cada credencial sin publicar nada. Úsalo al terminar y cada vez que cambies una contraseña: algunas redes retiran los permisos cuando lo haces.
