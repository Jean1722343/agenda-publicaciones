# Instalación

## 1. Tu cuenta de AWS

Si no tienes, créala en <https://aws.amazon.com/free>. Pide una tarjeta. Activa la verificación en dos pasos (MFA) del usuario raíz antes de seguir.

Las cuentas nuevas empiezan en un plan gratis que **termina a los seis meses o al acabarse los créditos**. Para que la agenda no se detenga ese día, pasa la cuenta al plan de pago desde *Billing*; los créditos que te queden se siguen usando.

## 2. Instala la parte de AWS

1. Entra a la consola de AWS y elige una región arriba a la derecha (por ejemplo, `us-east-1`).
2. Abre **CloudShell**, el icono `>_` de la barra superior.
3. Pega esto y contesta con tu correo cuando lo pida:

   ```bash
   git clone https://github.com/Jean1722343/agenda-publicaciones.git
   bash agenda-publicaciones/aws/desplegar.sh
   ```

4. Confirma el correo que te llega de AWS: sin eso no recibes avisos.
5. Descarga la llave con **Actions → Download file**. El instalador te dice la ruta de `agenda-aws.json`.

## 3. Conecta el panel

En tu computadora, dentro de la carpeta del proyecto:

```bash
python -m pip install -r requirements.txt
python -m agenda conectar-aws RUTA/agenda-aws.json
python -m agenda
```

El segundo comando guarda la llave en `~/.aws/credentials` y borra el archivo que descargaste. Borra también el de CloudShell:

```bash
rm agenda-publicaciones/aws/agenda-aws.json
```

Ahora [conecta tus redes](conectar-cuentas.md).

## Actualizar

En CloudShell, `git -C agenda-publicaciones pull` y otra vez `bash agenda-publicaciones/aws/desplegar.sh`. Lo que ya estaba agendado se conserva.

## Cambiar de computadora

Copia la carpeta `datos/` y crea una llave nueva con `bash agenda-publicaciones/aws/desplegar.sh nueva-llave`. La anterior deja de servir.

## Desinstalar

`bash agenda-publicaciones/aws/desplegar.sh borrar` detiene lo programado y quita todo de AWS menos los videos, que siguen en su cubeta de S3 hasta que la borres tú, y las credenciales, que están en Parameter Store bajo `/agenda/`.

## Si algo falla

| Lo que ves | Qué hacer |
|---|---|
| «El puerto 4340 está ocupado» | El panel ya está abierto, o usa `python -m agenda --puerto 4341`. Si cambias de puerto, conecta YouTube con ese mismo |
| Una publicación «atrasada» | Pasaron diez minutos y AWS no la atendió. Mira los registros de la función `agenda-publicar` en CloudWatch |
| TikTok sigue en «va para tu celular» | Abre la app con internet. Si pide el cable, conéctalo una vez con el panel abierto |
| «No salió» | El panel dice el motivo. Corrígelo y pulsa **Reintentar** |
| Salió en Facebook o Instagram, pero otros no lo ven | La app de Meta está sin publicar. Sigue [estos pasos](conectar-cuentas.md#publica-la-app) |
| «Revisar» | Pudo publicarse. **Míralo en la red** antes de elegir «Sí salió» o «Reintentar» |
