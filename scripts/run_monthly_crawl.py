"""每月定时采集入口（供 Windows 任务计划程序 / Linux cron 调用）。

流程：
  1. scan_njhouse 扫描“市场行情”栏目列表，刷新 data/njhouse/source_index.json
  2. 从索引中取最新的月度/合并篇统计期 period_start
  3. crawl_njhouse --period <最新期> --archive-images 采集入库并归档图表

运行日志写入 data/njhouse/logs/monthly_crawl_YYYYmmdd_HHMMSS.log。

用法（在项目根目录）：
    .\\.venv\\Scripts\\python.exe scripts\\run_monthly_crawl.py
"""
from __future__ import annotations

import json
import os
import sys
import traceback
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "houseprice.settings")


class _Tee:
    """把输出同时写到控制台与日志文件。"""

    def __init__(self, *streams):
        self._streams = streams

    def write(self, msg):
        for s in self._streams:
            try:
                s.write(msg)
            except Exception:
                pass
        return len(msg)

    def flush(self):
        for s in self._streams:
            try:
                s.flush()
            except Exception:
                pass


def main() -> int:
    import django

    django.setup()
    from django.core.management import call_command

    log_dir = ROOT / "data" / "njhouse" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / datetime.now().strftime("monthly_crawl_%Y%m%d_%H%M%S.log")

    with log_path.open("w", encoding="utf-8") as log_file:
        # stdout / stderr 都汇入同一个 Tee，避免控制台重复输出
        tee = _Tee(sys.stdout, log_file)
        old_stdout, old_stderr = sys.stdout, sys.stderr
        sys.stdout = sys.stderr = tee
        try:
            stamp = lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print(f"[{stamp()}] 1/3 扫描列表 scan_njhouse ...")
            call_command("scan_njhouse")

            index_path = ROOT / "data" / "njhouse" / "source_index.json"
            items = json.loads(index_path.read_text(encoding="utf-8"))
            periods = sorted(
                {
                    it.get("period_start", "")
                    for it in items
                    if it.get("category") in ("monthly", "merged")
                }
                - {""},
                reverse=True,
            )
            if not periods:
                raise RuntimeError("source_index.json 中没有可用的月度/合并篇统计期")
            latest = periods[0]

            print(f"[{stamp()}] 最新统计期：{latest}，2/3 采集并归档图表 crawl_njhouse ...")
            call_command("crawl_njhouse", period=latest, archive_images=True)
            print(f"[{stamp()}] 3/3 完成：最新统计期 {latest} 已入库，日志 {log_path}")

            # 采集成功后通知正在打开的统计页面刷新一次（服务未启动时忽略，数据已入库不受影响）
            notify_url = os.environ.get(
                "HOUSEPRICE_NOTIFY_URL", "http://127.0.0.1:8000/req001/notify/"
            )
            try:
                req = urllib.request.Request(
                    notify_url,
                    data=b"{}",
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=2) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                print(
                    f"[{stamp()}] 已通知页面刷新：version={payload.get('version')}，"
                    f"在线页面 {payload.get('notified', 0)} 个"
                )
            except Exception as exc:  # noqa: BLE001 页面服务未启动不影响采集结果
                print(
                    f"[{stamp()}] 页面通知未送达（{type(exc).__name__}: {exc}）；"
                    "数据已入库，下次打开页面自动显示最新数据"
                )
            return 0
        except Exception:
            traceback.print_exc()
            print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] 采集失败，详见上方异常；日志 {log_path}")
            return 1
        finally:
            sys.stdout, sys.stderr = old_stdout, old_stderr


if __name__ == "__main__":
    raise SystemExit(main())
