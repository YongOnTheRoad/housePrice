#!/bin/sh
# 容器启动入口：迁移 -> 收集静态文件 -> 启动 WSGI 服务
set -e

DB_DIR="$(dirname "${DJANGO_DB_PATH:-/data/db.sqlite3}")"
mkdir -p "$DB_DIR" "${STATIC_ROOT:-/app/staticfiles}" 2>/dev/null || true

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
    set -- gunicorn houseprice.wsgi:application \
        --bind "0.0.0.0:${GUNICORN_PORT:-8000}" \
        --workers "${GUNICORN_WORKERS:-2}" \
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
