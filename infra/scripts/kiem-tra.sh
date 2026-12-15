#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
INFRA_DIR=$(cd "$SCRIPT_DIR/.." && pwd)
export KUBECONFIG="${KUBECONFIG:-$INFRA_DIR/kubeconfig}"

kubectl get nodes -o wide
for ns in dt11-dev dt11-staging dt11-prod; do
  echo "=== Namespace: $ns ==="
  kubectl -n "$ns" get pvc,pods,svc,ingress -o wide
done

for host in dev.dt11-mlops.lab.local staging.dt11-mlops.lab.local dt11-mlops.lab.local; do
  echo "=== Health check: $host ==="
  curl --fail --silent --show-error -H "Host: $host" http://192.168.56.30/health
  echo
done
