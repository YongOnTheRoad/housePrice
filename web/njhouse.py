"""南京网上房地产（njhouse.com.cn）“市场行情”栏目采集公共模块。

接口来源（2026-12-21 实测）：
- 列表与正文：POST https://www.njhouse.com.cn/jsmart/web/content/findAllByParam
  参数：page.pageNumber / page.pageSize / searchable.orderTop=1 /
        searchable.title / searchable.categoryIds=23 / _d=<随机数>
  返回的每条记录自带完整 HTML 正文 content，无需再调详情接口。
- 站点无有效 robots.txt（请求返回首页 HTML），按保守间隔 >= 3 秒执行。
"""
from __future__ import annotations

import random
import re
import time
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional

import requests

BASE_URL = "https://www.njhouse.com.cn"
LIST_API = f"{BASE_URL}/jsmart/web/content/findAllByParam"
CATEGORY_ID = "23"  # 市场行情
DETAIL_URL_TMPL = BASE_URL + "/xwzxDetail.html?contentid={contentid}&categoryid=23"

PAGE_SIZE = 20
MIN_INTERVAL_SECONDS = 3.0  # 请求间隔下限，见 001 非功能需求
MAX_RETRIES = 3
TIMEOUT_SECONDS = 25

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    ),
    "X-Requested-With": "XMLHttpRequest",
    "Referer": f"{BASE_URL}/search.html?categoryid={CATEGORY_ID}",
}

_MONTHLY_RE = re.compile(r"^(\d{4})年(\d{1,2})(?:[—\-~至](\d{1,2}))?月")
_SPECIAL_RE = re.compile(r"上半年|下半年|年度|季度|全年")


@dataclass
class SourceItem:
    """一篇来源文章的索引记录。"""

    contentid: str
    title: str
    release_time: str
    category: str          # monthly / merged / special / unknown
    period_label: str      # 如 4-4、1-2；special 为空字符串
    period_start: str      # YYYY-MM；special 为空字符串
    period_end: str        # YYYY-MM；special 为空字符串
    url: str
    content_length: int = 0


class _Throttle:
    """保证相邻两次请求间隔不小于 MIN_INTERVAL_SECONDS。"""

    def __init__(self, min_interval: float = MIN_INTERVAL_SECONDS):
        self.min_interval = min_interval
        self._last = 0.0

    def wait(self) -> None:
        elapsed = time.monotonic() - self._last
        if self._last and elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last = time.monotonic()


def _post_json(data: dict, throttle: _Throttle, session: Optional[requests.Session] = None) -> dict:
    """带限速与重试的 POST，返回 JSON。失败重试 MAX_RETRIES 次后抛出异常。"""
    s = session or requests
    last_err: Optional[Exception] = None
    for attempt in range(1, MAX_RETRIES + 1):
        throttle.wait()
        try:
            r = s.post(LIST_API, data={**data, "_d": random.randint(0, 999)}, headers=HEADERS, timeout=TIMEOUT_SECONDS)
            r.raise_for_status()
            payload = r.json()
            if payload.get("code") not in (0, "0", None):
                raise RuntimeError(f"接口返回异常 code={payload.get('code')} message={payload.get('message')}")
            return payload
        except Exception as exc:  # noqa: BLE001 网络/解析异常统一重试
            last_err = exc
            time.sleep(min(2 ** attempt, 8))
    raise RuntimeError(f"请求失败（已重试 {MAX_RETRIES} 次）: {last_err}")


def fetch_all_pages(throttle: Optional[_Throttle] = None) -> list[dict]:
    """遍历“市场行情”全部分页，返回原始记录列表。"""
    throttle = throttle or _Throttle()
    session = requests.Session()
    first = _post_json(
        {
            "page.pageNumber": 1,
            "page.pageSize": PAGE_SIZE,
            "searchable.orderTop": 1,
            "searchable.title": "",
            "searchable.categoryIds": CATEGORY_ID,
        },
        throttle,
        session,
    )
    page_info = first.get("page") or {}
    total_pages = int(page_info.get("totalPageCount") or 1)
    rows: list[dict] = list(first.get("data") or [])
    for page in range(2, total_pages + 1):
        payload = _post_json(
            {
                "page.pageNumber": page,
                "page.pageSize": PAGE_SIZE,
                "searchable.orderTop": 1,
                "searchable.title": "",
                "searchable.categoryIds": CATEGORY_ID,
            },
            throttle,
            session,
        )
        rows.extend(payload.get("data") or [])
    return rows


def parse_title(title: str) -> dict:
    """解析文章标题，返回 category / period_label / period_start / period_end。"""
    title = re.sub(r"<[^>]+>", "", title or "").strip()
    if _SPECIAL_RE.search(title):
        return {"category": "special", "period_label": "", "period_start": "", "period_end": ""}
    m = _MONTHLY_RE.match(title)
    if not m:
        return {"category": "unknown", "period_label": "", "period_start": "", "period_end": ""}
    year = int(m.group(1))
    start_m = int(m.group(2))
    end_m = int(m.group(3)) if m.group(3) else start_m
    if not (1 <= start_m <= 12 and 1 <= end_m <= 12) or end_m < start_m:
        return {"category": "unknown", "period_label": "", "period_start": "", "period_end": ""}
    label = f"{start_m}-{end_m}"
    category = "monthly" if start_m == end_m else "merged"
    return {
        "category": category,
        "period_label": label,
        "period_start": f"{year:04d}-{start_m:02d}",
        "period_end": f"{year:04d}-{end_m:02d}",
    }


def build_index(rows: list[dict]) -> list[SourceItem]:
    """把接口原始记录转成索引条目，按统计期倒序（最新在前）。"""
    items: list[SourceItem] = []
    for row in rows:
        title = re.sub(r"<[^>]+>", "", row.get("title") or "").strip()
        parsed = parse_title(title)
        items.append(
            SourceItem(
                contentid=row.get("id", ""),
                title=title,
                release_time=(row.get("releaseTime") or "")[:10],
                url=DETAIL_URL_TMPL.format(contentid=row.get("id", "")),
                content_length=len(row.get("content") or ""),
                **parsed,
            )
        )
    items.sort(key=lambda x: (x.period_end or "0000-00", x.release_time), reverse=True)
    return items


def month_range(start_ym: str, end_ym: str) -> list[str]:
    """闭区间月份列表，如 ('2024-05','2024-08') -> ['2024-05',...,'2024-08']。"""
    sy, sm = map(int, start_ym.split("-"))
    ey, em = map(int, end_ym.split("-"))
    out = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def coverage_report(items: list[SourceItem]) -> dict:
    """统计可追溯月份：已覆盖月份、连续区间、缺失月份、非月度特例。"""
    monthly = [x for x in items if x.category in ("monthly", "merged") and x.period_start]
    special = [x for x in items if x.category == "special"]
    unknown = [x for x in items if x.category == "unknown"]
    covered: set[str] = set()
    for x in monthly:
        covered.update(month_range(x.period_start, x.period_end))
    if not covered:
        return {"earliest": "", "latest": "", "covered": [], "missing": [], "special": special, "unknown": unknown}
    earliest, latest = min(covered), max(covered)
    expected = month_range(earliest, latest)
    missing = [m for m in expected if m not in covered]
    return {
        "earliest": earliest,
        "latest": latest,
        "covered": sorted(covered),
        "missing": missing,
        "expected_count": len(expected),
        "covered_count": len(covered),
        "special": special,
        "unknown": unknown,
    }


def item_to_dict(item: SourceItem) -> dict:
    return asdict(item)