#!/usr/bin/env python3
"""Genera el token local de platform-admin sin imprimirlo."""

from pathlib import Path
import secrets


env_path = Path(__file__).resolve().parent.parent / ".env"
if not env_path.is_file():
    raise SystemExit("Falta .env en la raíz del proyecto")
lines = env_path.read_text(encoding="utf-8").splitlines()
matches = [i for i, line in enumerate(lines) if line.startswith("ADMIN_TOKEN=")]
if len(matches) > 1:
    raise SystemExit("ADMIN_TOKEN duplicado en .env")
if not matches:
    lines.append("ADMIN_TOKEN=" + secrets.token_hex(32))
    changed = True
else:
    index = matches[0]
    current = lines[index].split("=", 1)[1].strip()
    changed = not current or current.startswith("CAMBIAR_")
    if changed:
        lines[index] = "ADMIN_TOKEN=" + secrets.token_hex(32)
if changed:
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("Token local de administración configurado en .env; valor no mostrado")
