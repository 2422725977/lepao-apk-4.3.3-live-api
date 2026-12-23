#!/usr/bin/env bash
# 在 ECS (47.108.197.154) 上以 root 执行：把 relay 装成 systemd 服务 + nginx 反代。
# 前置：DNS 已加 A 记录  qq.codexi.cn → 47.108.197.154
# 用法： sudo bash deploy/install-ecs.sh
set -euo pipefail
REPO=${REPO:-/opt/lepao-qq}
HERE=$(cd "$(dirname "$0")/../.." && pwd)

# 1) 代码放到 /opt/lepao-qq（已在该目录则跳过）
if [ "$HERE" != "$REPO" ]; then mkdir -p "$REPO"; cp -R "$HERE"/. "$REPO"/; fi
cd "$REPO"

# 2) Node 18+（无则装 NodeSource 20）
if ! command -v node >/dev/null || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 18 ]; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
  apt-get install -y nodejs
fi

# 3) Chromium + 系统依赖（playwright 自带安装器）
cd "$REPO/tools/relay"
npm init -y >/dev/null 2>&1 || true
npm i playwright@latest --no-audit --no-fund
npx playwright install --with-deps chromium

# 4) systemd
cp deploy/lepao-qq-relay.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now lepao-qq-relay
systemctl --no-pager -l status lepao-qq-relay | head -8

# 5) nginx + 证书
cp deploy/nginx-lepao-qq.conf /etc/nginx/sites-available/lepao-qq
ln -sf /etc/nginx/sites-available/lepao-qq /etc/nginx/sites-enabled/lepao-qq
nginx -t && systemctl reload nginx
if [ "${SKIP_CERT:-0}" != "1" ]; then
  certbot --nginx -d qq.codexi.cn --non-interactive --agree-tos -m "${CERT_EMAIL:-admin@codexi.cn}" --redirect || true
fi
echo "done: https://qq.codexi.cn/"
