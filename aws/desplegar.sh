#!/usr/bin/env bash
# Crea o actualiza todo en AWS. Se corre en AWS CloudShell, que ya trae la CLI y tu sesión iniciada.
#
#   bash desplegar.sh                 instala o actualiza
#   bash desplegar.sh nueva-llave     cambia la llave del panel (y borra la anterior)
#   bash desplegar.sh borrar          quita todo menos los videos
#
# Se puede repetir sin miedo. La primera vez deja `agenda-aws.json`, que es lo que conecta el panel:
# descárgalo, úsalo una vez y bórralo.
set -euo pipefail
cd "$(dirname "$0")"
PILA=agenda-publicaciones
SALIDA=agenda-aws.json

dato() { aws cloudformation describe-stacks --stack-name "$PILA" \
           --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }

llaves() { aws iam list-access-keys --user-name "$1" --query 'AccessKeyMetadata[].AccessKeyId' --output text; }

crear_llave() {
  (umask 077; aws iam create-access-key --user-name "$1" --output json | python3 -c "
import json, sys
llave = json.load(sys.stdin)['AccessKey']
print(json.dumps({'id': llave['AccessKeyId'], 'secreto': llave['SecretAccessKey'], 'region': sys.argv[1],
                  'cubeta': sys.argv[2], 'funcion': sys.argv[3], 'rol_reloj': sys.argv[4]}))
" "$(aws configure get region || echo "$AWS_REGION")" "$(dato Cubeta)" "$(dato Funcion)" "$(dato RolReloj)" > "$SALIDA")
  echo "Llave del panel en: $(pwd)/$SALIDA  (descárgala con Actions → Download file)"
}

case "${1:-}" in
  nueva-llave)
    USUARIO=$(dato UsuarioPanel)
    for vieja in $(llaves "$USUARIO"); do
      [ "$vieja" = None ] || aws iam delete-access-key --user-name "$USUARIO" --access-key-id "$vieja"
    done
    crear_llave "$USUARIO"; exit ;;
  borrar)
    read -rp "Esto detiene todas las publicaciones programadas. Escribe BORRAR para seguir: " R
    [ "$R" = BORRAR ] || exit 1
    USUARIO=$(dato UsuarioPanel); CUBETA=$(dato Cubeta)
    for vieja in $(llaves "$USUARIO"); do
      [ "$vieja" = None ] || aws iam delete-access-key --user-name "$USUARIO" --access-key-id "$vieja"
    done
    aws cloudformation delete-stack --stack-name "$PILA"
    aws cloudformation wait stack-delete-complete --stack-name "$PILA"
    echo "Listo. Quedan los videos (s3://$CUBETA) y las credenciales (Parameter Store, /agenda/): bórralos a mano."
    exit ;;
  "") ;;
  *) echo "No conozco «$1»"; exit 1 ;;
esac

if aws cloudformation describe-stacks --stack-name "$PILA" >/dev/null 2>&1; then
  aws cloudformation deploy --stack-name "$PILA" --template-file plantilla.yaml \
    --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset
else
  read -rp "Correo para los avisos: " CORREO
  aws cloudformation deploy --stack-name "$PILA" --template-file plantilla.yaml \
    --capabilities CAPABILITY_IAM --parameter-overrides "Correo=$CORREO"
fi

(cd funcion && rm -f ../funcion.zip && zip -q ../funcion.zip publicar.py redes.py)
aws lambda update-function-code --function-name agenda-publicar --zip-file fileb://funcion.zip >/dev/null
aws lambda wait function-updated --function-name agenda-publicar
rm -f funcion.zip

USUARIO=$(dato UsuarioPanel)
LLAVES=$(llaves "$USUARIO")
if [ -z "$LLAVES" ] || [ "$LLAVES" = None ]; then crear_llave "$USUARIO"; fi
echo "Listo. Acepta la suscripción en el correo que te mandó AWS para recibir los avisos."
