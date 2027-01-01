#!/bin/sh
# 一键把项目部署到「与服务器共用同一个公网 IP」的形态：
#   公网 :80  ->  nginx  ->  127.0.0.1:8000  ->  Docker 容器
#
# 用法（在项目根目录执行）：
#   sudo sh deploy/setup-nginx-proxy.sh
#
# 前置条件：docker compose 已能正常拉起容器（docker compose up -d）
set -e

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
CONF_SRC="$PROJECT_DIR/deploy/nginx-houseprice.conf"
CONF_DST="/etc/nginx/sites-available/houseprice"
HOST_PORT="${HOST_PORT:-8000}"

echo "[1/6] 检查容器状态..."
if [ -z "$(docker compose -f "$PROJECT_DIR/docker-compose.yml" ps --status running -q web 2>/dev/null)" ]; then
    echo "  ⚠️  未发现运行中的 web 容器，先拉起："
    echo "     cd $PROJECT_DIR && sudo docker compose up -d"
    exit 1
fi
echo "  ✅ 容器运行中"

echo "[2/6] 备份已存在的 nginx 站点配置..."
if [ -f "$CONF_DST" ]; then
    cp "$CONF_DST" "$CONF_DST.bak.$(date +%Y%m%d%H%M%S)"
    echo "  已备份到 $CONF_DST.bak.*"
else
    echo "  无旧配置，跳过"
fi

echo "[3/6] 安装站点配置..."
cp "$CONF_SRC" "$CONF_DST"
# 按实际 HOST_PORT 修正 upstream 端口
sed -i "s|server 127.0.0.1:8000;|server 127.0.0.1:${HOST_PORT};|" "$CONF_DST"
ln -sf "$CONF_DST" /etc/nginx/sites-enabled/houseprice

echo "[4/6] 停用 nginx 默认站点（避免抢占 :80 default_server）..."
if [ -L /etc/nginx/sites-enabled/default ]; then
    rm -f /etc/nginx/sites-enabled/default
    echo "  已移除 sites-enabled/default（配置文件仍保留在 sites-available）"
else
    echo "  默认站点已停用"
fi

echo "[5/6] 校验并重载 nginx..."
nginx -t
systemctl reload nginx
echo "  ✅ nginx 已重载"

echo "[6/6] 自检..."
sleep 1
CODE=$(curl -sS -o /dev/null -w '%{http_code}' "http://127.0.0.1/" || echo 000)
HC=$(curl -sS -o /dev/null -w '%{http_code}' "http://127.0.0.1/healthz" || echo 000)
echo "  首页   http://127.0.0.1/         -> $CODE"
echo "  健康检查 http://127.0.0.1/healthz -> $HC"

if [ "$CODE" = "200" ] && [ "$HC" = "200" ]; then
    echo
    echo "✅ 本机反代已就绪。"
    echo
    echo "⚠️  还差最后一步：在【腾讯云控制台】放行端口"
    echo "   轻量应用服务器 -> 实例 -> 防火墙 -> 添加规则"
    echo "   应用类型: HTTP(80) | 协议: TCP | 端口: 80 | 来源: 0.0.0.0/0"
    echo
    echo "   放行后外部即可通过 http://<公网IP>/ 访问。"
else
    echo
    echo "❌ 自检未通过，请检查："
    echo "   systemctl status nginx"
    echo "   docker compose ps"
    echo "   tail -50 /var/log/nginx/houseprice.error.log"
    exit 1
fi
