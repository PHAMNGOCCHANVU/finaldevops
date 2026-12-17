#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
INFRA_DIR=$(cd "$SCRIPT_DIR/.." && pwd)
REPO_ROOT=$(cd "$INFRA_DIR/.." && pwd)

IMAGE="${IMAGE:-${DOCKERHUB_USER:-phamngocchanvu}/dt11-mlops-app:latest}"
TAR_NAME="dt11-mlops-app.tar"
TAR_HOST="$INFRA_DIR/$TAR_NAME"

echo "== Build image $IMAGE từ $REPO_ROOT"
docker build -t "$IMAGE" "$REPO_ROOT"
docker save "$IMAGE" -o "$TAR_HOST"

trap 'rm -f "$TAR_HOST"' EXIT

cd "$INFRA_DIR"
for node in k3s-server k3s-agent1 k3s-agent2; do
  echo "== Import $IMAGE vào $node"
  vagrant ssh "$node" -c "sudo k3s ctr -n k8s.io images import /vagrant/$TAR_NAME"
done
