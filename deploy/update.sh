#!/bin/bash
# 手动更新脚本（在本地执行，通过 SSH 远程更新服务器）
# 用法：./deploy/update.sh ubuntu@<EC2 公网 IP>

HOST="${1:?'用法: ./deploy/update.sh ubuntu@<IP>'}"

echo "🚀 正在部署到 $HOST ..."

ssh "$HOST" bash << 'REMOTE'
set -euo pipefail
cd /opt/echo
echo "--- git pull ---"
git pull origin main
echo "--- 安装依赖 ---"
venv/bin/pip install -r requirements.txt --quiet
echo "--- 重启服务 ---"
sudo systemctl restart echo
sleep 2
sudo systemctl status echo --no-pager
echo "✅ 部署完成"
REMOTE
