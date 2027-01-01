#!/bin/sh
# 云服务器（Linux）定时采集入口：由宿主机 cron 调用，在运行中的 web 容器内执行月度采集。
# 采集成功后 run_monthly_crawl.py 会向容器内 127.0.0.1:8000/req001/notify/ 发通知，
# 正在浏览 REQ-001 统计页的用户会立即收到 SSE 刷新事件。
set -eu

ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$ROOT"

DOCKER_BIN="${DOCKER_BIN:-$(command -v docker || true)}"
[ -n "$DOCKER_BIN" ] || DOCKER_BIN=/usr/bin/docker

"$DOCKER_BIN" compose exec -T web python scripts/run_monthly_crawl.py
