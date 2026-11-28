#!/usr/bin/env python3
"""API privada para administrar recursos de prueba de Kafka y RabbitMQ.

Escucha solo en 127.0.0.1 de la EC2 mediante Docker Compose. Las mutaciones
se limitan al prefijo demo- para proteger los recursos de compras. Exige un
token local distinto de las credenciales de RabbitMQ. Ningún secreto se
devuelve en respuestas ni se escribe en logs.
"""

import base64
import hmac
import json
import os
import re
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import ProxyHandler, Request, build_opener


HOST = "0.0.0.0"
PORT = 8091
NAME = re.compile(r"^demo-[a-z0-9][a-z0-9.-]{0,60}$")
KAFKA = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka-1:9092")
RABBIT_URL = os.environ.get("RABBIT_MGMT_URL", "http://rabbitmq-1:15672").rstrip("/")
TOKEN = os.environ.get("ADMIN_TOKEN", "")
RABBIT_USER = os.environ.get("RABBIT_USER", "")
RABBIT_PASSWORD = os.environ.get("RABBIT_PASSWORD", "")
VHOST = "%2F"
OPENER = build_opener(ProxyHandler({}))


class AdminError(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


def demo_name(name):
    if not NAME.fullmatch(name):
        raise AdminError(400, "Las mutaciones requieren un nombre demo- de hasta 65 caracteres")
    return name


def kafka_command(*args):
    try:
        result = subprocess.run(
            ["kafka-topics", "--bootstrap-server", KAFKA, *args],
            capture_output=True, text=True, timeout=20, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AdminError(503, "Kafka no responde") from exc
    if result.returncode:
        raise AdminError(502, (result.stderr or result.stdout).strip()[-500:])
    return result.stdout.strip()


def rabbit_request(method, path, payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    auth = base64.b64encode(f"{RABBIT_USER}:{RABBIT_PASSWORD}".encode()).decode()
    request = Request(
        RABBIT_URL + "/api" + path, data=body, method=method,
        headers={"Authorization": "Basic " + auth, "Content-Type": "application/json"},
    )
    try:
        with OPENER.open(request, timeout=8) as response:
            raw = response.read()
            return json.loads(raw) if raw else {"ok": True}
    except HTTPError as exc:
        raise AdminError(502, f"RabbitMQ devolvió HTTP {exc.code}") from None
    except URLError as exc:
        raise AdminError(503, "RabbitMQ no responde") from exc


def body_json(handler):
    try:
        length = int(handler.headers.get("Content-Length", "0"))
        if length < 1 or length > 4096:
            raise ValueError()
        value = json.loads(handler.rfile.read(length))
        if not isinstance(value, dict):
            raise ValueError()
        return value
    except (ValueError, json.JSONDecodeError):
        raise AdminError(400, "Se requiere un objeto JSON de hasta 4096 bytes") from None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # No registrar cabeceras, payloads ni tokens de administración.
        print("platform-admin", self.command, urlsplit(self.path).path, flush=True)

    def respond(self, status, value):
        data = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_request(self):
        if not hmac.compare_digest(self.headers.get("X-Admin-Token", ""), TOKEN):
            raise AdminError(401, "Token de administración requerido")
        parts = [unquote(part) for part in urlsplit(self.path).path.split("/") if part]
        if len(parts) < 2 or parts[0] != "api" or parts[1] != "v1":
            raise AdminError(404, "Ruta no encontrada")
        route = parts[2:]
        if route == ["kafka", "topics"]:
            if self.command == "GET":
                return 200, {"topics": kafka_command("--list").splitlines()}
            if self.command == "POST":
                data = body_json(self)
                name = demo_name(str(data.get("name", "")))
                try:
                    partitions = int(data.get("partitions", 3))
                    replicas = int(data.get("replicas", 3))
                except (TypeError, ValueError):
                    raise AdminError(400, "Particiones y réplicas deben ser números") from None
                if not 1 <= partitions <= 12 or not 1 <= replicas <= 3:
                    raise AdminError(400, "Particiones 1-12 y réplicas 1-3")
                kafka_command("--create", "--if-not-exists", "--topic", name,
                              "--partitions", str(partitions), "--replication-factor", str(replicas))
                return 201, {"name": name, "partitions": partitions, "replicas": replicas}
        if len(route) == 3 and route[:2] == ["kafka", "topics"]:
            name = route[2]
            if self.command == "GET":
                return 200, {"description": kafka_command("--describe", "--topic", name)}
            if self.command == "DELETE":
                demo_name(name)
                kafka_command("--delete", "--topic", name)
                return 200, {"deleted": name}
            if self.command == "PATCH":
                demo_name(name)
                data = body_json(self)
                try:
                    retention = int(data.get("retentionMs"))
                except (TypeError, ValueError):
                    raise AdminError(400, "retentionMs debe ser un número") from None
                if not 60000 <= retention <= 2592000000:
                    raise AdminError(400, "retentionMs fuera de rango")
                result = subprocess.run(
                    ["kafka-configs", "--bootstrap-server", KAFKA, "--entity-type", "topics",
                     "--entity-name", name, "--alter", "--add-config", f"retention.ms={retention}"],
                    capture_output=True, text=True, timeout=20, check=False,
                )
                if result.returncode:
                    raise AdminError(502, (result.stderr or result.stdout).strip()[-500:])
                return 200, {"name": name, "retentionMs": retention}
        if route == ["rabbit", "queues"]:
            if self.command == "GET":
                queues = rabbit_request("GET", f"/queues/{VHOST}")
                return 200, {"queues": [{"name": q["name"], "messages": q.get("messages", 0)} for q in queues]}
            if self.command == "POST":
                name = demo_name(str(body_json(self).get("name", "")))
                rabbit_request("PUT", f"/queues/{VHOST}/{quote(name)}",
                               {"durable": True, "auto_delete": False, "arguments": {}})
                return 201, {"name": name}
        if len(route) == 3 and route[:2] == ["rabbit", "queues"] and self.command == "DELETE":
            name = demo_name(route[2])
            rabbit_request("DELETE", f"/queues/{VHOST}/{quote(name)}?if-empty=true&if-unused=true")
            return 200, {"deleted": name}
        if route == ["rabbit", "exchanges"]:
            if self.command == "GET":
                exchanges = rabbit_request("GET", f"/exchanges/{VHOST}")
                return 200, {"exchanges": [{"name": e["name"], "type": e["type"]} for e in exchanges]}
            if self.command == "POST":
                data = body_json(self)
                name = demo_name(str(data.get("name", "")))
                kind = data.get("type")
                if kind not in ("direct", "topic"):
                    raise AdminError(400, "type debe ser direct o topic")
                rabbit_request("PUT", f"/exchanges/{VHOST}/{quote(name)}",
                               {"type": kind, "durable": True, "auto_delete": False,
                                "internal": False, "arguments": {}})
                return 201, {"name": name, "type": kind}
        if len(route) == 3 and route[:2] == ["rabbit", "exchanges"] and self.command == "DELETE":
            name = demo_name(route[2])
            rabbit_request("DELETE", f"/exchanges/{VHOST}/{quote(name)}?if-unused=true")
            return 200, {"deleted": name}
        if route == ["rabbit", "bindings"]:
            if self.command == "GET":
                bindings = rabbit_request("GET", f"/bindings/{VHOST}")
                return 200, {"bindings": [
                    {"source": b["source"], "destination": b["destination"],
                     "routingKey": b["routing_key"], "propertiesKey": b["properties_key"]}
                    for b in bindings if b.get("source")
                ]}
            if self.command == "POST":
                data = body_json(self)
                exchange = demo_name(str(data.get("exchange", "")))
                queue = demo_name(str(data.get("queue", "")))
                key = str(data.get("routingKey", ""))
                if not key or len(key) > 100:
                    raise AdminError(400, "routingKey inválida")
                rabbit_request("POST", f"/bindings/{VHOST}/e/{quote(exchange)}/q/{quote(queue)}",
                               {"routing_key": key, "arguments": {}})
                return 201, {"exchange": exchange, "queue": queue, "routingKey": key}
        if len(route) == 5 and route[:2] == ["rabbit", "bindings"] and self.command == "DELETE":
            exchange = demo_name(route[2])
            queue = demo_name(route[3])
            properties = route[4]
            if not properties or len(properties) > 128 or "/" in properties:
                raise AdminError(400, "propertiesKey inválida")
            rabbit_request("DELETE", f"/bindings/{VHOST}/e/{quote(exchange)}/q/{quote(queue)}/{quote(properties, safe='')}")
            return 200, {"deleted": True}
        raise AdminError(404, "Ruta no encontrada")

    def route(self):
        try:
            status, value = self.handle_request()
        except AdminError as exc:
            status, value = exc.status, {"error": exc.message}
        except Exception:
            status, value = 500, {"error": "Fallo interno de administración"}
        self.respond(status, value)

    do_GET = route
    do_POST = route
    do_PATCH = route
    do_DELETE = route


if __name__ == "__main__":
    if len(TOKEN) < 32 or not RABBIT_USER or not RABBIT_PASSWORD:
        raise SystemExit("Configura ADMIN_TOKEN (mínimo 32 caracteres) y credenciales RabbitMQ")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
