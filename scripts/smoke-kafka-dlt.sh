#!/usr/bin/env bash
set -euo pipefail

# Publica un evento deliberadamente invalido para verificar reintentos y DLT.
# Solo para la EC2 de plataforma; no toca pedidos, pagos ni stock.
cd "${PEDIDOS360_ROOT:-$(dirname "$0")/..}"
compose=(docker compose -f docker-compose.platform-ec2.yml)
topic=navegacion-productos.DLT

offsets() {
  "${compose[@]}" exec -T kafka-1 kafka-get-offsets \
    --bootstrap-server kafka-1:9092 --topic "$topic" |
    awk -F: '{ total += $3 } END { print total + 0 }'
}

before=$(offsets)
marker="smoke-invalid-$(date +%s)-$$"
printf '{"eventId":"%s","type":"INVALIDO"}\n' "$marker" |
  "${compose[@]}" exec -T kafka-1 kafka-console-producer \
    --bootstrap-server kafka-1:9092 --topic navegacion-productos

for attempt in $(seq 1 15); do
  after=$(offsets)
  if (( after > before )); then
    echo "OK: evento invalido -> reintentos -> ${topic}"
    echo "Offsets DLT: ${before} -> ${after}"
    echo "Marcador sintetico: ${marker}"
    exit 0
  fi
  sleep 2
done

echo "No aumento el offset de ${topic}; revisa logs de analytics-recommendations" >&2
exit 1
