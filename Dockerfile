# syntax=docker/dockerfile:1

# ---------- 构建阶段：装依赖 ----------
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 国内镜像源可用 build-arg 覆盖，默认用腾讯云（与宿主机 pip 配置一致）
ARG PIP_INDEX_URL=http://mirrors.tencentyun.com/pypi/simple
ARG PIP_TRUSTED_HOST=mirrors.tencentyun.com

COPY requirements.txt .
RUN pip install --prefix=/install \
        --index-url "${PIP_INDEX_URL}" \
        --trusted-host "${PIP_TRUSTED_HOST}" \
        -r requirements.txt


# ---------- 运行阶段 ----------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    DJANGO_SETTINGS_MODULE=houseprice.settings \
    DJANGO_DEBUG=0 \
    DJANGO_ALLOWED_HOSTS=* \
    DJANGO_DB_PATH=/data/db.sqlite3 \
    GUNICORN_WORKERS=1 \
    GUNICORN_THREADS=8 \
    GUNICORN_PORT=8000 \
    GUNICORN_TIMEOUT=60

# curl 用于 HEALTHCHECK；其余保持 slim 最小依赖
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# 依赖从 builder 拷过来，避免运行镜像带编译工具链
COPY --from=builder /install /usr/local

WORKDIR /app

# 先拷代码，再建不落 run 的用户
COPY manage.py ./
COPY houseprice ./houseprice
COPY web ./web
COPY templates ./templates
COPY static ./static
# 定时采集脚本 + 归档数据/区级证据 + 首次启动的 SQLite 初始快照（data/njhouse/seed_db.sqlite3）
COPY scripts ./scripts
COPY data ./data

# 非 root 运行
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /data /app/staticfiles \
    && chown -R appuser:appuser /app /data

COPY --chown=appuser:appuser docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

USER appuser

# SQLite 落在挂载卷上，容器重建不丢数据
VOLUME ["/data"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${GUNICORN_PORT}/healthz" || exit 1

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["gunicorn", "houseprice.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--worker-class", "gthread", \
     "--workers", "1", \
     "--threads", "8", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]
