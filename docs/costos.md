# Costos

Cálculo para **cinco cuentas, un video diario de 40 MB en cada una y las cuatro redes** (unas 600 publicaciones al mes). Precios de `us-east-1` en diciembre de 2026; revisa los vigentes en la [calculadora de AWS](https://calculator.aws).

## AWS

| Servicio | Uso | Al mes |
|---|---|---|
| S3 | Unos 3 GB con dos semanas en cola | alrededor de $0.07 USD |
| Transferencia | Unos 24 GB; los primeros 100 GB son gratis | $0 |
| EventBridge Scheduler, Lambda, SNS | Muy por debajo de su uso gratis | $0 |
| Parameter Store | Parámetros estándar | $0 |

En total, **menos de medio dólar al mes**. La plantilla crea un presupuesto de 2 USD que te escribe al llegar a la mitad. Ojo: un presupuesto **avisa, no apaga nada**.

## Las redes

Instagram, Facebook y YouTube no cobran por usar su API. YouTube permite unas 100 subidas diarias por proyecto.

TikTok pasa por Buffer:

| Cuentas de TikTok | Buffer |
|---|---|
| Hasta 3 | Gratis |
| Más de 3 | Plan de pago, desde $5 USD al mes por canal con pago anual ([precios](https://buffer.com/pricing)) |

En el plan de pago se cobran todos los canales conectados, no solo los que pasan de tres: cinco TikTok serían unos $25 USD al mes.
