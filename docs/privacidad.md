# Privacidad

Agenda Publicaciones es una herramienta personal: cada quien la instala en su propia computadora y en su propia cuenta de AWS. No hay un servidor central ni nadie más que reciba tus datos.

**Qué usa de Google.** Con tu permiso, lee el nombre de tu canal de YouTube y sube los videos que tú agendas. No lee, cambia ni borra nada más.

**Dónde se guarda.** El permiso de Google se guarda cifrado en Parameter Store, en la cuenta de AWS de quien instaló la agenda. Los videos se guardan en su almacén privado de S3 y se borran cuando ya se publicaron.

**Con quién se comparte.** Con nadie. Cada video se envía solo a las redes que tú eliges. No hay publicidad, analítica ni venta de datos.

**Cómo retirarlo.** Desconecta la red en el panel y quita el acceso en <https://myaccount.google.com/permissions>.

**Dudas.** Abre un *issue* en este repositorio.
