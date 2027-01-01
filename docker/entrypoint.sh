#!/bin/sh
# 容器启动入口：迁移 -> 收集静态文件 -> 启动 WSGI 服务
set -e

DB_PATH="${DJANGO_DB_PATH:-/data/db.sqlite3}"
DB_DIR="$(dirname "$DB_PATH")"
mkdir -p "$DB_DIR" "${STATIC_ROOT:-/app/staticfiles}" 2>/dev/null || true

HAS_DATA=0
if [ -s "$DB_PATH" ]; then
    if python - "$DB_PATH" <<'PY'
import sqlite3, sys
try:
    conn = sqlite3.connect(sys.argv[1])
    count = conn.execute("SELECT COUNT(*) FROM raw_monthly_deal").fetchone()[0]
except Exception:
    count = 0
sys.exit(0 if count > 0 else 1)
PY
    then
        HAS_DATA=1
    fi
fi

# 首次启动（空卷）或旧部署的空库（无 REQ-001 业务表/无记录）时，导入随项目打包的初始快照
if [ "$HAS_DATA" -eq 0 ] && [ -s /app/data/njhouse/seed_db.sqlite3 ]; then
    echo "[entrypoint] 未检测到已采集数据：导入初始数据库快照（30 个统计期、542 条记录）..."
    rm -f "$DB_PATH-wal" "$DB_PATH-shm" "$DB_PATH-journal"
    cp /app/data/njhouse/seed_db.sqlite3 "$DB_PATH"
fi

echo "[entrypoint] 数据库迁移..."
python manage.py migrate --noinput

echo "[entrypoint] 收集静态文件..."
python manage.py collectstatic --noinput --clear >/dev/null

# 允许挂载自定义初始化脚本（如自动创建 admin 账号）
if [ -d /docker-entrypoint-init.d ]; then
    for f in /docker-entrypoint-init.d/*.sh; do
        [ -f "$f" ] || continue
        echo "[entrypoint] 执行初始化脚本 $f"
        sh "$f"
    done
fi

# 参数归一化：
#   （空）或 -开头  -> 默认 gunicorn
#   gunicorn       -> 补默认参数
#   manage.py ...  -> 转成 python manage.py ...
#   其他命令        -> 原样执行（如 sh / bash / curl）
start_gunicorn() {
    # 必须单进程 + 多线程（gthread）：
    #   - SSE 长连接与 notify 广播在进程内共享事件中心，多进程会导致通知随机落空；
    #   - gthread 线程模型下，SSE 长连接占用线程时仍能处理其他页面请求。
    set -- gunicorn houseprice.wsgi:application \
        --bind "0.0.0.0:${GUNICORN_PORT:-8000}" \
        --worker-class gthread \
        --workers "${GUNICORN_WORKERS:-1}" \
        --threads "${GUNICORN_THREADS:-8}" \
        --timeout "${GUNICORN_TIMEOUT:-60}" \
        --access-logfile - \
        --error-logfile -
    exec "$@"
}

if [ "$#" -eq 0 ]; then
    start_gunicorn
fi

case "$1" in
    -*)
        start_gunicorn
        ;;
    gunicorn)
        start_gunicorn
        ;;
    manage.py)
        shift
        echo "[entrypoint] 执行: python manage.py $*"
        exec python manage.py "$@"
        ;;
    *)
        echo "[entrypoint] 执行自定义命令: $*"
        exec "$@"
        ;;
esac
