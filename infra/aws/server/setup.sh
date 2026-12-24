#!/bin/bash
# Runs once, when the server starts for the first time. Everything else arrives with deploy.sh.
set -euxo pipefail

# 1 GB of swap: the server has 1 GB of memory, and a deploy briefly runs one container more.
fallocate -l 1G /swapfile
chmod 600 /swapfile
mkswap /swapfile
swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab

dnf install -y docker jq
plugins=/usr/libexec/docker/cli-plugins
mkdir -p "$plugins"
curl -fsSL --retry 5 -o "$plugins/docker-compose" \
  https://github.com/docker/compose/releases/download/v5.8.1/docker-compose-linux-x86_64
echo "cf2713394ca63900da5d00e0be12045634cea93a504e1ab2f2ae24eed7f2d359  $plugins/docker-compose" | sha256sum -c
chmod +x "$plugins/docker-compose"
systemctl enable --now docker
