#!/usr/bin/env python3
"""Comprueba el límite de cuatro inicios de pago contra el API Gateway real.

Pide un access token de Entra ID sin mostrarlo ni guardarlo. Crea tres sesiones
de Webpay *de integración* que no se completan y espera HTTP 429 en la cuarta.
No realiza cargos ni publica órdenes.
"""

from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
import json
import threading
import urllib.error
import urllib.request
from uuid import uuid4


PAYMENTS_URL = "https://d4ehy77hhb.execute-api.us-east-1.amazonaws.com/api/v1/payments"


def main() -> int:
    token = getpass("Access token de la sesión (no se mostrará): ").strip()
    if token.startswith("Bearer "):
        token = token[7:].strip()
    if token.count(".") != 2:
        print("Token inválido: pega un access token JWT, no un ID token ni una contraseña")
        return 2

    alias = "demo" + uuid4().hex[:16]
    body = json.dumps({"amount": 1000, "cardAlias": alias}).encode("utf-8")
    barrier = threading.Barrier(4)

    def start(_: int) -> tuple[int, str]:
        request = urllib.request.Request(
            PAYMENTS_URL, data=body, method="POST",
            headers={"Authorization": "Bearer " + token,
                     "Content-Type": "application/json",
                     "Origin": "https://100.48.154.224"},
        )
        barrier.wait(timeout=10)
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                return response.status, json.load(response).get("status", "")
        except urllib.error.HTTPError as error:
            try:
                status = json.load(error).get("status", "")
            except (json.JSONDecodeError, UnicodeDecodeError):
                status = ""
            return error.code, status

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(start, range(4)))
    except (OSError, threading.BrokenBarrierError) as error:
        print(f"No se pudo completar la prueba de red: {type(error).__name__}")
        return 1

    initiated = results.count((201, "INITIATED"))
    blocked = results.count((429, "BLOCKED"))
    print(f"Inicios Webpay de integración: {initiated}; bloqueados HTTP 429: {blocked}")
    if initiated == 3 and blocked == 1:
        print("OK: el cuarto intento con el mismo alias en 10 s se bloqueó en AWS")
        print("No se completó ningún pago ni se publicó una orden")
        return 0
    print("Resultado inesperado; códigos HTTP:", sorted(code for code, _ in results))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
