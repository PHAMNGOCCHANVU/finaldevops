#!/usr/bin/env bash
set -euo pipefail

K3S_VERSION="${K3S_VERSION:-v1.36.3+k3s1}"
NODE_IP="${NODE_IP:-192.168.56.30}"
IFACE=$(ip -o -4 addr show | awk -v ip="$NODE_IP" '$4 ~ "^" ip "/" {print $2; exit}')

if [[ -z "$IFACE" ]]; then
  echo "Không tìm thấy card mạng mang địa chỉ $NODE_IP" >&2
  exit 1
fi

curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION="$K3S_VERSION" sh -s - server \
  --node-ip "$NODE_IP" \
  --flannel-iface "$IFACE" \
  --tls-san "$NODE_IP" \
  --write-kubeconfig-mode 0644

if ! command -v helm >/dev/null 2>&1; then
  curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
fi

install -m 600 /var/lib/rancher/k3s/server/node-token /vagrant/.k3s-token
sed "s/127.0.0.1/$NODE_IP/" /etc/rancher/k3s/k3s.yaml > /vagrant/kubeconfig
chmod 600 /vagrant/kubeconfig
kubectl get nodes -o wide
