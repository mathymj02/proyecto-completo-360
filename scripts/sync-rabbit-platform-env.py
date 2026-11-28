#!/usr/bin/env python3
"""Sincroniza solo las credenciales Rabbit entre las dos EC2 por SSH.

Requiere autorización del propietario para el origen y destino concretos.
No imprime las credenciales ni crea un archivo local con ellas.
"""

import argparse
import ipaddress
import json
import shlex
import subprocess
from pathlib import Path


SOURCE_ENV = "/home/ec2-user/proyecto-completo-360/.env"
TARGET_ENV = "/home/ec2-user/proyecto-completo-360-core/.env"

TARGET_CODE = r"""
import json, os, pathlib, sys, tempfile
path = pathlib.Path('/home/ec2-user/proyecto-completo-360-core/.env')
if not path.is_file():
    raise SystemExit('Falta .env en la EC2 original')
values = json.load(sys.stdin)
lines = path.read_text().splitlines()
for key, value in values.items():
    prefix = key + '='
    lines = [line for line in lines if not line.startswith(prefix)]
    lines.append(prefix + value)
fd, name = tempfile.mkstemp(prefix='.env.', dir=path.parent)
try:
    with os.fdopen(fd, 'w') as output:
        output.write('\n'.join(lines) + '\n')
    os.chmod(name, 0o600)
    os.replace(name, path)
except BaseException:
    os.unlink(name)
    raise
print('Credenciales Rabbit de plataforma configuradas en .env local')
"""


def ssh_args(key: Path, ip: str) -> list[str]:
    ipaddress.ip_address(ip)
    return ["ssh", "-i", str(key), "-o", "BatchMode=yes",
            "-o", "StrictHostKeyChecking=yes", f"ec2-user@{ip}"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--source-ip", required=True)
    parser.add_argument("--target-ip", required=True)
    args = parser.parse_args()
    if not args.key.is_file():
        parser.error("No existe la llave SSH")

    source = subprocess.run(
        ssh_args(args.key, args.source_ip)
        + [f"grep -E '^(RABBIT_USER|RABBIT_PASSWORD)=' {SOURCE_ENV}"],
        capture_output=True, text=True, check=False,
    )
    if source.returncode != 0:
        raise SystemExit("No se pudieron leer las variables Rabbit en la EC2 nueva")
    values = {}
    for line in source.stdout.splitlines():
        key, sep, value = line.partition("=")
        if sep and key in ("RABBIT_USER", "RABBIT_PASSWORD"):
            values[key] = value
    if set(values) != {"RABBIT_USER", "RABBIT_PASSWORD"}:
        raise SystemExit("Falta RABBIT_USER o RABBIT_PASSWORD en la EC2 nueva")
    if any(not value or "\r" in value or "\n" in value
           or "CAMBIAR" in value for value in values.values()):
        raise SystemExit("Las variables Rabbit contienen valores de ejemplo o inválidos")

    target_values = {
        "PLATFORM_RABBIT_USER": values["RABBIT_USER"],
        "PLATFORM_RABBIT_PASSWORD": values["RABBIT_PASSWORD"],
    }
    target = subprocess.run(
        ssh_args(args.key, args.target_ip)
        + ["python3 -c " + shlex.quote(TARGET_CODE)],
        input=json.dumps(target_values), capture_output=True, text=True, check=False,
    )
    if target.returncode != 0:
        raise SystemExit("No se pudo actualizar .env en la EC2 original")
    print(target.stdout.strip())


if __name__ == "__main__":
    main()
