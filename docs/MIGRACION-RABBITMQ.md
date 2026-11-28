# Migración de compras al clúster RabbitMQ de la segunda EC2

La EC2 original conserva `rabbitmq-pedidos360` y su volumen. La EC2 nueva aloja
`rabbitmq-1` y `rabbitmq-2`; `rabbitmq-1` publica AMQP por la IP privada. El
archivo `docker-compose.rabbit-platform-core-ec2.yml` cambia solo la conexión
de `orders-service`, catálogo, notificaciones y envíos. No borra el broker
anterior ni sus mensajes. Dos nodos conectados no convierten las colas clásicas
en colas replicadas: esta topología demuestra el clúster, pero no garantiza
continuidad si cae el nodo que aloja la cola.

## Antes de cambiar

1. Confirmar en EC2 que ambas instancias están `Running`, sus IP privadas siguen
   siendo las configuradas y TCP 5672 de la EC2 nueva admite únicamente al
   grupo de seguridad de la original.
2. Consultar `rabbitmqctl list_queues name messages_ready messages_unacknowledged`
   en el broker anterior. Procesar las compras pendientes antes del cambio.
   Consultar también las colas nuevas; conservar las DLQ para la evidencia.
3. La EC2 original necesita `PLATFORM_RABBIT_USER` y
   `PLATFORM_RABBIT_PASSWORD` en su `.env` ignorado, iguales al usuario y la
   contraseña del broker nuevo. Con autorización explícita del propietario y
   las claves SSH verificadas, ejecutar desde el equipo local
   `python scripts/sync-rabbit-platform-env.py --key RUTA_LLAVE --source-ip IP_PUBLICA_NUEVA --target-ip IP_PUBLICA_ORIGINAL`.
   El script copia solo estas dos variables por SSH; no muestra sus valores.
   No publicar `.env` ni la salida completa de `docker compose config`.
4. En `~/proyecto-completo-360-core` de la EC2 original, actualizar `main` con
   `git pull --ff-only`. Conservar intacto `~/proyecto-completo`, que tiene
   cambios locales de HTTPS. Ejecutar `docker compose config --quiet` con los
   archivos Compose de abajo y comprobar la conexión privada a `5672`.

## Cambio controlado

En la EC2 original, usar siempre el mismo proyecto y la configuración local:

```bash
cd ~/proyecto-completo-360-core
base=(docker compose --project-directory "$PWD" --env-file "$PWD/.env" -p proyecto-completo \
  -f "$PWD/docker-compose.live-ec2.yml" \
  -f "$PWD/docker-compose.kafka-core-ec2.yml" \
  -f "$PWD/docker-compose.frontend-gateway-ec2.yml")
"${base[@]}" -f "$PWD/docker-compose.rabbit-platform-core-ec2.yml" config --quiet
"${base[@]}" -f "$PWD/docker-compose.rabbit-platform-core-ec2.yml" up -d --no-deps --force-recreate orders-service
"${base[@]}" -f "$PWD/docker-compose.rabbit-platform-core-ec2.yml" up -d --no-deps --force-recreate catalogo-api notifications-service envios-service
```

El productor se cambia primero: si una compra entra durante el cambio, queda
en la cola nueva mientras arrancan los consumidores. Comprobar sus logs antes
de hacer otra compra. Crear una orden de prueba, observar su `ORD-...`,
verificar que `orders_audit_queue` recibe el evento topic `orders.created` y
que catálogo, envíos y notificaciones consumen sus colas principales. Para
mostrar persistencia, detener catálogo temporalmente, crear una orden,
observar `stock_queue Ready=1`, iniciarlo y observar `Ready=0` junto al log de
stock. Probar una DLQ con un mensaje sintético separado; no rechazar una compra
real para esa demostración.

Si falla el arranque o el consumo, recrear los cuatro servicios con `base` sin
el overlay Rabbit. **Revisar antes las colas del clúster nuevo:** cualquier
mensaje ya publicado allí seguirá allí; volver al broker antiguo no lo mueve
automáticamente. No borrar ninguno de los volúmenes Rabbit durante la prueba.

## Estado observado el 28-11-2026

La migración de configuración está aplicada. El productor y los tres
consumidores apuntan a `172.31.42.125`; catálogo, notificaciones y envíos
establecieron tres conexiones AMQP `running` desde la EC2 original. Los cuatro
servicios arrancaron y el frontend siguió respondiendo `200`. Se guardaron
etiquetas `rollback-rabbit-20261128` para sus imágenes anteriores. El broker
viejo y sus volúmenes siguen disponibles. Aún falta publicar una orden nueva
para confirmar el flujo completo, el destino topic y el comportamiento al
detener temporalmente catálogo.

La compra Webpay `ORD-EC8733FC` confirmó luego publicación y consumo en las
tres colas principales; la copia topic quedó en `orders_audit_queue`. Catálogo
descontó stock y envíos generó una guía. Notificaciones recibió la orden, pero
el envío SMTP falló y su mensaje fue a `notifications_dlq`. Esto demuestra el
camino de error; no se debe afirmar que se envió correo. Para probar
persistencia sin una segunda deducción de stock, usar una copia de esa orden
ya procesada mediante `scripts/smoke-rabbit-persistence.py`, con catálogo
detenido; el consumidor la descartará por `orderId` duplicado al reiniciarse.

**Prueba realizada:** con catálogo detenido, el script colocó la copia en
`stock_queue` y RabbitMQ mostró `Ready=1`, mientras `orders_audit_queue`
conservó `Ready=1`. Al reiniciar catálogo, la cola de stock pasó a `Ready=0`
y el log indicó «Orden ya procesada, se omite: ORD-EC8733FC». La prueba no
descontó stock por segunda vez.
