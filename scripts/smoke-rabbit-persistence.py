#!/usr/bin/env python3
"""Reenvía a stock_queue una orden ya procesada para probar persistencia.

Ejecutar SOLO con catalogo-api detenido. El consumidor deduplica por orderId,
por lo que la orden no vuelve a descontar stock. La fuente es la copia
existente de orders_audit_queue y se mantiene allí mediante requeue.
"""

import base64
import json
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


if len(sys.argv) != 2 or not sys.argv[1].startswith("ORD-"):
    raise SystemExit("Uso: python3 scripts/smoke-rabbit-persistence.py ORD-EXISTENTE")
order_id = sys.argv[1]
root = Path(__file__).resolve().parent.parent
values = {}
for line in (root / ".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        values[key] = value.strip().strip('"\'')
auth = base64.b64encode(f'{values["RABBIT_USER"]}:{values["RABBIT_PASSWORD"]}'.encode()).decode()
opener = build_opener(ProxyHandler({}))


def api(method, path, payload=None):
    request = Request(
        "http://127.0.0.1:15672/api" + path,
        data=None if payload is None else json.dumps(payload).encode(), method=method,
        headers={"Authorization": "Basic " + auth, "Content-Type": "application/json"},
    )
    try:
        with opener.open(request, timeout=10) as response:
            raw = response.read()
            return json.loads(raw) if raw else None
    except HTTPError as exc:
        raise SystemExit(f"Management API HTTP {exc.code} en {path}") from None


state = api("GET", "/queues/%2F/stock_queue")
if state.get("consumers") or state.get("messages"):
    raise SystemExit("Cancelado: stock_queue debe estar vacía y sin consumidores")
audit = api("POST", "/queues/%2F/orders_audit_queue/get", {
    "count": 20, "ackmode": "ack_requeue_true", "encoding": "auto", "truncate": 100000,
})
matches = []
for message in audit:
    try:
        if json.loads(message["payload"]).get("orderId") == order_id:
            matches.append(message)
    except (ValueError, KeyError):
        pass
if len(matches) != 1:
    raise SystemExit("Cancelado: la cola de auditoría no contiene exactamente una copia de esa orden")
message = matches[0]
properties = message.get("properties", {})
properties["delivery_mode"] = 2
result = api("POST", "/exchanges/%2F/amq.default/publish", {
    "properties": properties,
    "routing_key": "stock_queue",
    "payload": message["payload"],
    "payload_encoding": "string",
})
if not result.get("routed"):
    raise SystemExit("El broker no enrutó la copia a stock_queue")
print(f"Copia persistente de {order_id} en stock_queue; la auditoría conserva el original")
