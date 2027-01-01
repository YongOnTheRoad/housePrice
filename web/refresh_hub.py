"""REQ-001 页面刷新事件中心（进程内发布/订阅）。

工作方式：
  - 浏览器打开 /req001/ 后建立一条 SSE 长连接（/req001/events/）；
  - 爬虫任务（scripts/run_monthly_crawl.py）执行成功后 POST /req001/notify/；
  - notify 视图把最新数据版本推给所有已连接的页面，页面收到事件后刷新一次。

说明：当前项目以本地单进程 runserver 运行，进程内队列即可完成推送；
若以后改为多进程/多容器部署，可把 publish 接到 Redis Pub/Sub 或消息队列，
页面侧 EventSource 逻辑不需要改。
"""
from __future__ import annotations

import queue
import threading
from typing import Any

_subscribers: set[queue.Queue] = set()
_lock = threading.Lock()


def subscribe() -> queue.Queue:
    q: queue.Queue = queue.Queue(maxsize=8)
    with _lock:
        _subscribers.add(q)
    return q


def unsubscribe(q: queue.Queue) -> None:
    with _lock:
        _subscribers.discard(q)


def publish(payload: dict[str, Any]) -> int:
    """向所有在线页面广播刷新事件，返回成功入队的订阅者数量。"""
    with _lock:
        targets = list(_subscribers)
    sent = 0
    for q in targets:
        try:
            if q.full():
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
            q.put_nowait(payload)
            sent += 1
        except Exception:  # noqa: BLE001 单个订阅者异常不影响其他页面
            pass
    return sent


def subscriber_count() -> int:
    with _lock:
        return len(_subscribers)
