#!/usr/bin/env python3
"""Configura Gmail SMTP en el .env privado de la EC2 original.

Ejecutar en terminal interactiva dentro del checkout que usa Docker Compose.
La contraseña de aplicación se lee sin eco y nunca se imprime ni se envía a Git.
"""

from getpass import getpass
import os
from pathlib import Path
import re
import tempfile


root = Path(__file__).resolve().parent.parent
env_path = root / ".env"
if not env_path.is_file():
    raise SystemExit("Falta .env junto al proyecto; no se creará uno incompleto")

email = input("Gmail remitente: ").strip()
if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
    raise SystemExit("Dirección de correo inválida")
password = "".join(getpass("Contraseña de aplicación (no se mostrará): ").split())
if len(password) != 16 or not password.isalnum():
    raise SystemExit("Se esperan 16 caracteres de la contraseña de aplicación de Google")

updates = {"MAIL_USERNAME": email, "MAIL_PASSWORD": password, "MAIL_FROM": email}
lines = env_path.read_text(encoding="utf-8").splitlines()
seen = set()
for index, line in enumerate(lines):
    key = line.split("=", 1)[0]
    if key in updates:
        lines[index] = f"{key}={updates[key]}"
        seen.add(key)
for key in updates.keys() - seen:
    lines.append(f"{key}={updates[key]}")

temp_path = None
try:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=root,
                                     prefix=".env-mail-", delete=False) as temp:
        temp_path = Path(temp.name)
        temp.write("\n".join(lines) + "\n")
    os.chmod(temp_path, 0o600)
    os.replace(temp_path, env_path)
finally:
    if temp_path and temp_path.exists():
        temp_path.unlink()

print("SMTP Gmail configurado en .env local; no se mostró la contraseña")
print("Recrea solo notifications-service para aplicar el cambio")
