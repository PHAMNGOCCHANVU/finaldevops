#!/usr/bin/env bash
set -euo pipefail

ROOT="${ROOT:-/workspace}"
export KUBECONFIG="${KUBECONFIG:-/workspace/infra/kubeconfig}"

kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  --namespace monitoring -f "$ROOT/monitoring/helm/values-kps.yaml" --wait --timeout 10m

kubectl apply -f "$ROOT/monitoring/servicemonitor.yaml"
kubectl apply -f "$ROOT/monitoring/prometheus-rules.yaml"
kubectl apply -f "$ROOT/monitoring/grafana-dashboard-cm.yaml"
kubectl apply -f "$ROOT/monitoring/nhan-canh-bao.yaml"
