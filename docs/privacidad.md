# Privacidad

Agenda Publicaciones es una herramienta personal: cada quien la instala en su propia computadora y en su propia cuenta de AWS. No hay un servidor central ni nadie más que reciba tus datos.

**Qué usa de Google.** Con tu permiso, lee el nombre de tu canal de YouTube y sube los videos que tú agendas. No lee, cambia ni borra nada más.

**Qué usa de Meta.** Con tu permiso, lee el nombre de tus páginas de Facebook y de los Instagram ligados a ellas, y publica ahí los videos y las imágenes que tú agendas. No lee mensajes, comentarios ni datos de tus seguidores.

**Dónde se guarda.** Los permisos de Google y de Meta se guardan cifrados en Parameter Store, en la cuenta de AWS de quien instaló la agenda. Los videos y las imágenes se guardan en su almacén privado de S3 y se borran cuando ya se publicaron o, si son para TikTok, cuando llegaron a tu celular.

**Con quién se comparte.** Con nadie. Cada archivo se envía solo a las redes que tú eliges. No hay publicidad, analítica ni venta de datos.

**Cómo retirarlo.** Desconecta la red en el panel: eso borra su permiso guardado. Quita además el acceso en <https://myaccount.google.com/permissions> si es YouTube, o revoca el token en la configuración de tu portafolio de Meta.

**Dudas.** Abre un *issue* en este repositorio.
