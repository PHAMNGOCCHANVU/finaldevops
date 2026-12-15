#!/usr/bin/env bash
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl jq postgresql-client
swapoff -a
sed -i.bak '/\sswap\s/s/^/#/' /etc/fstab
