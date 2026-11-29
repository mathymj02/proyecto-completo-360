#!/usr/bin/env python3
"""Verifica Kafka -> analítica -> WebSocket usando un evento sintético.

Ejecutar desde la EC2 de plataforma. No inicia un pago ni modifica el catálogo.
Solo usa la biblioteca estándar de Python y el smoke test Kafka existente.
"""

import base64
import json
import os
from pathlib import Path
import socket
import subprocess
import sys


ROOT = Path(os.environ.get("PEDIDOS360_ROOT", Path(__file__).resolve().parent.parent))


def local_setting(name: str) -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip()
    raise ValueError(f"Falta {name} en el .env local")


def read_frame(stream) -> dict:
    first = stream.read(2)
    if len(first) != 2 or first[0] & 0x0F != 1:
        raise RuntimeError("No se recibió una trama de texto WebSocket")
    length = first[1] & 0x7F
    if length == 126:
        length = int.from_bytes(stream.read(2), "big")
    elif length == 127:
        length = int.from_bytes(stream.read(8), "big")
    if length > 65536:
        raise RuntimeError("Trama WebSocket inesperadamente grande")
    payload = stream.read(length)
    if len(payload) != length:
        raise RuntimeError("Trama WebSocket incompleta")
    return json.loads(payload.decode("utf-8"))


def main() -> int:
    host = local_setting("PLATFORM_PRIVATE_IP")
    origin = local_setting("FRONTEND_ORIGIN")
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    request = (
        "GET /ws/metrics HTTP/1.1\r\n"
        f"Host: {host}:8088\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        f"Origin: {origin}\r\n\r\n"
    )

    with socket.create_connection((host, 8088), timeout=10) as connection:
        connection.settimeout(35)
        connection.sendall(request.encode("ascii"))
        stream = connection.makefile("rb")
        status = stream.readline().decode("ascii", "replace").strip()
        while stream.readline() not in (b"\r\n", b"\n", b""):
            pass
        if len(status.split()) < 2 or status.split()[1] != "101":
            raise RuntimeError(f"Handshake WebSocket falló: {status}")

        before = read_frame(stream)
        run = subprocess.run(
            ["bash", str(ROOT / "scripts" / "smoke-kafka-analytics.sh")],
            cwd=ROOT, capture_output=True, text=True, timeout=35, check=False,
        )
        if run.returncode:
            raise RuntimeError(f"Prueba Kafka falló: {run.stderr.strip()}")

        for _ in range(5):
            after = read_frame(stream)
            if after["productViews"] > before["productViews"]:
                print("OK: Kafka -> analítica -> WebSocket en la misma conexión")
                print(f"productViews: {before['productViews']} -> {after['productViews']}")
                print("Evento sintético; no es una vista de un usuario real")
                return 0
        raise RuntimeError("La conexión siguió abierta, pero no llegó la métrica nueva")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
