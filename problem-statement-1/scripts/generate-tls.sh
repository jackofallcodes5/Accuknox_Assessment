#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${1:-wisecow}"
HOST="${2:-wisecow.local}"
SECRET_NAME="wisecow-tls"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout "${TMP_DIR}/tls.key" \
  -out "${TMP_DIR}/tls.crt" \
  -subj "/CN=${HOST}/O=wisecow" \
  -addext "subjectAltName=DNS:${HOST}"

kubectl create namespace "${NAMESPACE}" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "${NAMESPACE}" create secret tls "${SECRET_NAME}" \
  --cert="${TMP_DIR}/tls.crt" \
  --key="${TMP_DIR}/tls.key" \
  --dry-run=client -o yaml | kubectl apply -f -

echo "TLS secret '${SECRET_NAME}' applied in namespace '${NAMESPACE}' for host '${HOST}'."
