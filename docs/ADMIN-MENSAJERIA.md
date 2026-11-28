# Administración privada de Kafka y RabbitMQ

`platform-admin` es un microservicio HTTP que corre en la segunda EC2. Usa los
clientes `kafka-topics` y `kafka-configs` para administrar Kafka y la
Management API de RabbitMQ para administrar colas, exchanges y bindings. Se
publica **solo en `127.0.0.1:8091`** del host. Todas las rutas requieren
`X-Admin-Token`, generado en el `.env` local con
`python3 scripts/init-admin-token.py`. La red Docker mantiene privados los
brokers. El token no se imprime ni se versiona.

| Recurso | Rutas | Función |
| --- | --- | --- |
| Kafka topics | `GET/POST /api/v1/kafka/topics` | Listar y crear |
| Kafka topic | `GET/PATCH/DELETE /api/v1/kafka/topics/{name}` | Describir, cambiar retención y eliminar |
| RabbitMQ queues | `GET/POST /api/v1/rabbit/queues`, `DELETE /api/v1/rabbit/queues/{name}` | Listar, crear y eliminar cola vacía sin consumidores |
| RabbitMQ exchanges | `GET/POST /api/v1/rabbit/exchanges`, `DELETE /api/v1/rabbit/exchanges/{name}` | Listar, crear direct/topic y eliminar exchange sin uso |
| RabbitMQ bindings | `GET/POST /api/v1/rabbit/bindings`, `DELETE /api/v1/rabbit/bindings/{exchange}/{queue}/{propertiesKey}` | Listar, crear y eliminar binding |

Las mutaciones aceptan **solo nombres `demo-...`**. Así la demostración puede
crear, modificar y borrar recursos sin tocar `intentos-pago`, `stock_queue` u
otros recursos del negocio. Lecturas sí permiten inspeccionar los reales.
Un token incorrecto responde `401`. La lista de recursos reales no se
expone públicamente, porque el puerto está ligado a localhost.

## Despliegue y demostración

En `~/proyecto-completo-360` de la EC2 nueva:

```bash
git pull --ff-only
python3 scripts/init-admin-token.py
docker compose -f docker-compose.platform-ec2.yml up -d --no-deps platform-admin
python3 scripts/smoke-platform-admin.py
```

El smoke test comprueba autenticación, protección de recursos de negocio,
creación y modificación de un topic de 3 particiones y 3 réplicas, y creación
de cola, exchange topic y binding. Al final borra solo los recursos `demo-`
que creó. Kafka UI y RabbitMQ Management muestran el estado visual, mientras
este microservicio ofrece operaciones programables para la pauta EP5.

Esta topología comparte una sola EC2 para todos los brokers; sus réplicas no
protegen frente a la caída completa de esa EC2.
