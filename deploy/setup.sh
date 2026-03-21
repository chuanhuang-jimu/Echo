#!/bin/bash
# Echo Bot 服务器一次性初始化脚本
# 用法：ssh 到 EC2 后执行 bash deploy/setup.sh
# 适用系统：Ubuntu 22.04 / 24.04（Amazon Linux 请将 apt 替换为 yum/dnf，用户名换为 ec2-user）
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/YOUR_ORG/Echo.git}"
INSTALL_DIR="/opt/echo"
SERVICE_USER="${USER:-ubuntu}"

echo "=== [1/5] 安装系统依赖 ==="
sudo apt-get update -q
sudo apt-get install -y python3.11 python3.11-venv git

echo "=== [2/5] 克隆代码到 $INSTALL_DIR ==="
if [ -d "$INSTALL_DIR" ]; then
    echo "目录已存在，执行 git pull..."
    cd "$INSTALL_DIR" && git pull origin main
else
    sudo git clone "$REPO_URL" "$INSTALL_DIR"
    sudo chown -R "$SERVICE_USER":"$SERVICE_USER" "$INSTALL_DIR"
fi

echo "=== [3/5] 创建虚拟环境并安装依赖 ==="
cd "$INSTALL_DIR"
python3.11 -m venv venv
venv/bin/pip install --upgrade pip -q
venv/bin/pip install -r requirements.txt -q

echo "=== [4/5] 安装 systemd 服务 ==="
# 替换服务文件中的用户名占位符
sed "s/User=ubuntu/User=$SERVICE_USER/" deploy/echo.service | sudo tee /etc/systemd/system/echo.service > /dev/null
sudo systemctl daemon-reload
sudo systemctl enable echo

echo "=== [5/5] 检查 .env 文件 ==="
if [ ! -f "$INSTALL_DIR/.env" ]; then
    echo ""
    echo "⚠️  请创建 .env 文件后再启动服务："
    echo "    cp $INSTALL_DIR/.env.example $INSTALL_DIR/.env"
    echo "    nano $INSTALL_DIR/.env   # 填写真实的 Token 和 API Key"
    echo ""
    echo "填写完毕后执行："
    echo "    sudo systemctl start echo"
    echo "    sudo systemctl status echo"
else
    sudo systemctl start echo
    sudo systemctl status echo --no-pager
    echo ""
    echo "✅ Echo Bot 已启动！"
fi
