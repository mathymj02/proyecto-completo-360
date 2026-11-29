#!/usr/bin/env bash
set -euo pipefail

# Ejecutar en la EC2 nueva, que tiene LabInstanceProfile asociado.
# Solo consulta estado y recuento; no imprime datos personales ni credenciales.
table="${DYNAMODB_TABLE:-Pedidos360Events}"
region="${AWS_REGION:-us-east-1}"

echo "Identidad temporal de la EC2:"
aws sts get-caller-identity --query Arn --output text

echo "Tabla y estado en ${region}:"
aws dynamodb describe-table --table-name "$table" --region "$region" \
  --query 'Table.[TableName,TableStatus,BillingModeSummary.BillingMode]' --output text

echo "Eventos en la consulta (tabla de laboratorio pequeña):"
aws dynamodb scan --table-name "$table" --region "$region" \
  --select COUNT --query Count --output text

echo "Para la demostración visual: AWS Console → DynamoDB → Tables → ${table} → Explore table items"
