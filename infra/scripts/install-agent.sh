#!/usr/bin/env bash
set -euo pipefail

NODE_IP="${1:?Dùng: install-agent.sh <node-ip>}"
SERVER_IP="${SERVER_IP:-192.168.56.30}"
K3S_VERSION="${K3S_VERSION:-v1.36.3+k3s1}"
TOKEN_FILE=/vagrant/.k3s-token
IFACE=$(ip -o -4 addr show | awk -v ip="$NODE_IP" '$4 ~ "^" ip "/" {print $2; exit}')

[[ -n "$IFACE" ]] || { echo "Không tìm thấy card mạng $NODE_IP" >&2; exit 1; }
[[ -r "$TOKEN_FILE" ]] || { echo "Chưa có token từ server" >&2; exit 1; }

curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION="$K3S_VERSION" \
  K3S_URL="https://${SERVER_IP}:6443" K3S_TOKEN="$(cat "$TOKEN_FILE")" sh -s - agent \
  --node-ip "$NODE_IP" --flannel-iface "$IFACE"
