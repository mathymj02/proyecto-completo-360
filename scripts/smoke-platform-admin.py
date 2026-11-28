#!/usr/bin/env python3
"""Prueba endpoints de administración con recursos aislados demo-."""

import json
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener


root = Path(__file__).resolve().parent.parent
token = next((line.split("=", 1)[1].strip() for line in (root / ".env").read_text().splitlines()
              if line.startswith("ADMIN_TOKEN=")), "")
if len(token) < 32:
    raise SystemExit("Ejecuta scripts/init-admin-token.py primero")
opener = build_opener(ProxyHandler({}))
base = "http://127.0.0.1:8091/api/v1"


def api(method, path, payload=None, authorized=True):
    data = None if payload is None else json.dumps(payload).encode()
    headers = {"Content-Type": "application/json"}
    if authorized:
        headers["X-Admin-Token"] = token
    request = Request(base + path, method=method, data=data, headers=headers)
    try:
        with opener.open(request, timeout=30) as response:
            return response.status, json.load(response)
    except HTTPError as exc:
        return exc.code, json.load(exc)


assert api("GET", "/kafka/topics", authorized=False)[0] == 401
assert api("DELETE", "/kafka/topics/intentos-pago")[0] == 400
assert api("DELETE", "/rabbit/queues/stock_queue")[0] == 400
print("OK: token obligatorio y recursos reales protegidos")

suffix = uuid.uuid4().hex[:8]
name = "demo-admin-" + suffix
created_topic = created_queue = created_exchange = created_binding = False
try:
    status, _ = api("POST", "/kafka/topics", {"name": name, "partitions": 3, "replicas": 3})
    assert status == 201, f"Kafka create HTTP {status}"
    created_topic = True
    status, result = api("GET", "/kafka/topics/" + name)
    assert status == 200 and "PartitionCount: 3" in result["description"]
    assert "ReplicationFactor: 3" in result["description"]
    assert api("PATCH", "/kafka/topics/" + name, {"retentionMs": 600000})[0] == 200
    print("OK: Kafka crear, describir y actualizar topic de tres particiones/réplicas")

    assert api("POST", "/rabbit/queues", {"name": name})[0] == 201
    created_queue = True
    assert api("POST", "/rabbit/exchanges", {"name": name, "type": "topic"})[0] == 201
    created_exchange = True
    assert api("POST", "/rabbit/bindings", {"exchange": name, "queue": name,
                                            "routingKey": "demo.#"})[0] == 201
    created_binding = True
    status, result = api("GET", "/rabbit/bindings")
    assert status == 200
    binding = next(item for item in result["bindings"]
                   if item["source"] == name and item["destination"] == name)
    assert api("DELETE", "/rabbit/bindings/" + name + "/" + name + "/" +
               quote(binding["propertiesKey"], safe=""))[0] == 200
    created_binding = False
    print("OK: RabbitMQ crear y listar cola, exchange topic y binding")
finally:
    if created_queue:
        assert api("DELETE", "/rabbit/queues/" + name)[0] == 200
    if created_exchange:
        assert api("DELETE", "/rabbit/exchanges/" + name)[0] == 200
    if created_topic:
        assert api("DELETE", "/kafka/topics/" + name)[0] == 200
print("OK: recursos demo eliminados; colas y topics de la aplicación intactos")
