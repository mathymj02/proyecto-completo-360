# Pagos de prueba con Webpay Plus

**Estado:** el código de `ms-pago`, la pantalla de retorno y un botón separado
de Webpay de prueba están desplegados. La compra normal sigue disponible. La
integración completa aún debe probarse con un pago aprobado y una orden. Usar
exclusivamente el ambiente de integración público de Transbank y tarjetas de
prueba descritas en su documentación.

## Flujo

1. Desde el frontend abierto en la URL de API Gateway o la IP HTTPS de EC2, Angular envía el total
   y un **alias de prueba** a `POST /api/v1/payments`. El alias nunca es un
   número de tarjeta.
2. Nginx de la EC2 original envía la solicitud por la red privada a `ms-pago`
   en la EC2 nueva. `ms-pago` valida el JWT de Microsoft Entra ID, registra
   el intento en su propia MariaDB y solicita a Webpay un token y una URL.
3. El navegador envía el token a la página de Webpay. La tarjeta se introduce
   solo allí. El backend no recibe PAN ni CVV.
4. `ms-pago` compara el encabezado `Origin` con la lista CORS permitida y envía
   a Webpay la URL de retorno del mismo origen donde empezó la compra. Si no
   recibe `Origin`, usa la URL base configurada. Webpay regresa a
   `/api/v1/payments/return/:paymentId`. Esta ruta acepta GET y POST y responde 303 hacia la
   pantalla Angular. El token viaja en el fragmento URL, que el navegador no
   envía al servidor frontend. Angular envía `token_ws` a `ms-pago`, que confirma la
   transacción con Webpay y compara ID, monto, estado y código de respuesta.
5. Solo si el pago queda `AUTHORIZED`, Angular publica la orden en
   `orders-service`. Este envía el evento a RabbitMQ; catálogo, notificaciones
   y envíos lo consumen de forma asíncrona. El carrito se vacía después.
6. Cada transición de pago publica un evento en `intentos-pago` de Kafka. La
   analítica incrementa intentos y alertas, y envía la instantánea por
   WebSocket al panel.

```text
Angular -> API Gateway -> Nginx -> ms-pago -> Webpay integración
                                   | MariaDB propia
                                   | Kafka: intentos-pago -> analítica -> WebSocket
Webpay -> Gateway /api/v1/payments/return/:id -> Nginx -> ms-pago
ms-pago -> 303 -> Angular /payment-return -> ms-pago /commit -> orders-service -> RabbitMQ
```

## Antifraude de demostración

La regla bloquea el cuarto intento con el mismo alias dentro de diez
segundos. Guarda un hash SHA-256 con una sal local, no el alias en claro. Esta
regla demuestra un control de frecuencia en el laboratorio; **no identifica
la tarjeta real**. Webpay Plus captura la tarjeta fuera de nuestra aplicación
y este flujo no recibe un identificador estable de ella.

## Despliegue y límites

`docker-compose.platform-ec2.yml` define `mariadb-pagos` con volumen propio y
`ms-pago`. `scripts/init-payment-env.py` prepara el `.env` local: genera dos
contraseñas de base y la sal, y coloca las credenciales **públicas** del
ambiente de integración. No imprime secretos. El nombre del comercio y las
claves productivas no se versionan. El puerto 8087 se publica solo en la IP
privada de la EC2 nueva; su grupo de seguridad debe aceptar TCP 8087 desde el
grupo de seguridad de la EC2 original. El frontend usa la ruta del Gateway
para llamar a `/api/v1/payments`, que pasa por Nginx y llega a `ms-pago`.

La URL base de retorno se configura como el origen HTTPS del Gateway. En
peticiones del navegador, `ms-pago` usa el origen real de la compra si figura
en `FRONTEND_ORIGINS`; esto permite la URL de Gateway y la IP HTTPS de EC2.
La orden pendiente vive en `sessionStorage`, que el navegador separa por
origen. Las transacciones iniciadas antes de esta corrección conservan su URL
de retorno original.
El 28-11-2026 se verificó un pago aprobado en integración: el commit respondió
`200`, MariaDB registró un `AUTHORIZED` y la orden `ORD-EC8733FC` fue publicada
en RabbitMQ y consumida por catálogo, notificaciones y envíos. El 29-11 se
probó otra transacción con la tarjeta de rechazo de integración: el frontend
mostró que Webpay no autorizó el pago, MariaDB registró `DECLINED`, analítica
consumió ese estado desde Kafka y no se observó una orden nueva en RabbitMQ.
Aún falta probar recuperación ante fallos de publicación. El correo SMTP no
salió: el consumidor de notificaciones envió ese mensaje a su DLQ. Una transacción
aprobada y una orden son operaciones distintas;
si falla la publicación de orden tras aprobarse el pago, la interfaz debe
mostrar el error y evitar repetir el cobro.

Fuentes: [inicio con credenciales de integración](https://transbankdevelopers.com/documentacion/como_empezar),
[flujo Webpay Plus](https://transbankdevelopers.com/documentacion/webpay-plus).
