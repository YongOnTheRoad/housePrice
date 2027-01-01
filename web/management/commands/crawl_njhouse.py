"""Django 管理命令：采集南京网上房地产“市场行情”月度数据并落库（REQ-001）。

写库策略：当前表 raw_monthly_deal 始终保存最新值；同键旧值及每次变更
都会追加到 raw_monthly_deal_history（只增不删），满足“旧数据保留不删”。

用法示例：
    python manage.py crawl_njhouse --period 2026-04          # 抓取单个统计期（按起始月 YYYY-MM 匹配）
    python manage.py crawl_njhouse --all                     # 全量回溯抓取全部月度/合并篇
    python manage.py crawl_njhouse --manual-csv <csv路径>     # 人工录入兜底（CSV）
    python manage.py crawl_njhouse --period 2026-04 --archive-images   # 同时归档该期图表原图
"""
from __future__ import annotations

import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from web import njhouse, njhouse_parse
from web.deal_store import save_deal_with_history
from web.models import CrawlLog, HouseTypeDimension, RawMonthlyDeal

BASE_DIR = Path(settings.BASE_DIR)
IMAGE_DIR = BASE_DIR / "data" / "njhouse" / "images"
DEFAULT_DIM = [
    ("商品房", "新房", "含商品住宅、商业办公、车位储藏室等"),
    ("商品住宅", "新房", "商品房中的住宅部分"),
    ("二手房", "二手房", "二手房整体（网签口径）"),
    ("二手住宅", "二手房", "二手房中的住宅部分"),
]


def ensure_dimensions() -> None:
    for raw, canonical, note in DEFAULT_DIM:
        HouseTypeDimension.objects.get_or_create(
            raw_term=raw, defaults={"canonical_name": canonical, "caliber_note": note}
        )


class Command(BaseCommand):
    help = "采集南京网上房地产月度数据并落库（REQ-001）"

    def add_arguments(self, parser):
        parser.add_argument("--period", help="统计期起始月，格式 YYYY-MM，如 2026-04")
        parser.add_argument("--all", action="store_true", help="全量回溯抓取全部月度/合并篇")
        parser.add_argument("--manual-csv", help="人工录入 CSV 文件路径（data_status=manual）")
        parser.add_argument("--archive-images", action="store_true", help="同时下载该期正文图表原图到 data/njhouse/images/")

    # ------------------------------------------------------------------ 入口
    def handle(self, *args, **options):
        ensure_dimensions()
        if options["manual_csv"]:
            self._import_manual(Path(options["manual_csv"]))
            return
        if not options["all"] and not options["period"]:
            raise CommandError("请指定 --period YYYY-MM、--all 或 --manual-csv")

        try:
            rows = njhouse.fetch_all_pages()
        except Exception as exc:  # noqa: BLE001 列表接口失败：告警并转人工
            now = timezone.now()
            CrawlLog.objects.create(
                period_label="fetch_list", period_start="", period_end="", source_url=njhouse.LIST_API,
                status=CrawlLog.STATUS_FAILED,
                error=f"列表接口请求失败（已重试 {njhouse.MAX_RETRIES} 次），转人工：{exc}"[:2000],
                started_at=now, finished_at=now,
            )
            raise CommandError(f"列表接口请求失败（已重试 {njhouse.MAX_RETRIES} 次），已告警并转人工：{exc}") from exc
        items = njhouse.build_index(rows)
        content_by_id = {str(r.get("id")): r.get("content") or "" for r in rows}
        candidates = [x for x in items if x.category in ("monthly", "merged")]
        if options["period"]:
            candidates = [x for x in candidates if x.period_start == options["period"]]
            if not candidates:
                raise CommandError(f"未找到起始月为 {options['period']} 的文章")
        candidates.sort(key=lambda x: x.period_start)

        ok_cnt = 0
        for it in candidates:
            try:
                self._crawl_one(it, content_by_id.get(it.contentid, ""), archive_images=options["archive_images"])
                ok_cnt += 1
            except Exception as exc:  # noqa: BLE001 单期失败不阻断其他期
                now = timezone.now()
                CrawlLog.objects.create(
                    period_label=it.period_label, period_start=it.period_start, period_end=it.period_end,
                    source_url=it.url, status=CrawlLog.STATUS_FAILED, error=str(exc)[:2000],
                    started_at=now, finished_at=now,
                )
                self.stderr.write(f"[失败] {it.period_label} {it.title}: {exc}")
        self.stdout.write(self.style.SUCCESS(f"完成：{ok_cnt}/{len(candidates)} 期采集成功"))

    # ------------------------------------------------------------------ 单期采集
    def _crawl_one(self, it: njhouse.SourceItem, html: str, archive_images: bool = False) -> None:
        started = timezone.now()
        if not html.strip():
            raise RuntimeError("正文为空")
        recs = njhouse_parse.parse_article(html)
        if not recs:
            raise RuntimeError("未解析出任何全市级指标")

        saved = 0
        for r in recs:
            # 写库前先留旧值快照：新值覆盖当前表，旧值永久保留在 raw_monthly_deal_history
            save_deal_with_history(
                lookup={
                    "period_start": it.period_start,
                    "period_end": it.period_end,
                    "district": r.district,
                    "house_type": r.house_type,
                    "stage": r.stage,
                },
                defaults={
                    "period_label": it.period_label,
                    "deal_count": r.deal_count,
                    "deal_area": r.deal_area,
                    "avg_price": r.avg_price,
                    "unit": r.unit,
                    "data_status": r.data_status,
                    "evidence": r.evidence,
                    "source_url": it.url,
                },
            )
            saved += 1

        img_cnt = 0
        if archive_images:
            img_cnt = self._archive_images(it.period_start, html)

        CrawlLog.objects.create(
            period_label=it.period_label, period_start=it.period_start, period_end=it.period_end,
            source_url=it.url, status=CrawlLog.STATUS_SUCCESS, record_count=saved,
            started_at=started, finished_at=timezone.now(),
            error=("" if img_cnt == 0 else ""),
        )
        msg = f"[成功] {it.period_label} {it.title} -> 全市级 {saved} 条"
        if archive_images:
            msg += f"，图表 {img_cnt} 张"
        self.stdout.write(msg)

    # ------------------------------------------------------------------ 图片归档
    def _archive_images(self, period_start: str, html: str) -> int:
        import re
        import time

        import requests

        srcs = re.findall(r'<img[^>]+src="([^"]+)"', html)
        out_dir = IMAGE_DIR / period_start
        out_dir.mkdir(parents=True, exist_ok=True)
        count = 0
        for src in srcs:
            url = src if src.startswith("http") else njhouse.BASE_URL + src
            fname = Path(src).name or f"{count}.png"
            path = out_dir / fname
            if path.exists():
                count += 1
                continue
            for attempt in range(1, njhouse.MAX_RETRIES + 1):
                try:
                    time.sleep(njhouse.MIN_INTERVAL_SECONDS)
                    resp = requests.get(url, headers={"User-Agent": njhouse.HEADERS["User-Agent"]}, timeout=njhouse.TIMEOUT_SECONDS)
                    resp.raise_for_status()
                    path.write_bytes(resp.content)
                    count += 1
                    break
                except Exception:  # noqa: BLE001
                    if attempt == njhouse.MAX_RETRIES:
                        raise
                    time.sleep(2 ** attempt)
        return count

    # ------------------------------------------------------------------ 人工录入
    def _import_manual(self, csv_path: Path) -> None:
        if not csv_path.exists():
            raise CommandError(f"CSV 文件不存在：{csv_path}")
        required = ["period_label", "period_start", "period_end", "district", "house_type", "stage", "source_url"]
        allowed_status = {
            "manual": RawMonthlyDeal.STATUS_MANUAL,
            "not_published": RawMonthlyDeal.STATUS_NOT_PUBLISHED,
        }
        inserted = updated = 0
        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            missing = [c for c in required if c not in (reader.fieldnames or [])]
            if missing:
                raise CommandError(f"CSV 缺少必填列：{missing}")
            for i, row in enumerate(reader, start=2):
                for c in required:
                    if not (row.get(c) or "").strip():
                        raise CommandError(f"第 {i} 行缺少必填值：{c}")
                status_key = (row.get("data_status") or "manual").strip() or "manual"
                if status_key not in allowed_status:
                    raise CommandError(
                        f"第 {i} 行 data_status 仅允许 manual / not_published，收到：{status_key}"
                    )
                status = allowed_status[status_key]
                try:
                    deal_count = int(float(row["deal_count"])) if (row.get("deal_count") or "").strip() else None
                    deal_area = Decimal(row["deal_area"]) if (row.get("deal_area") or "").strip() else None
                    avg_price = Decimal(row["avg_price"]) if (row.get("avg_price") or "").strip() else None
                except (ValueError, InvalidOperation) as exc:
                    raise CommandError(f"第 {i} 行数值格式错误：{exc}") from exc
                evidence = (row.get("evidence") or "").strip()
                if status == RawMonthlyDeal.STATUS_MANUAL and deal_count is None and deal_area is None and avg_price is None:
                    raise CommandError(f"第 {i} 行套数/面积/均价至少填一项")
                if status == RawMonthlyDeal.STATUS_NOT_PUBLISHED and not evidence:
                    raise CommandError(f"第 {i} 行 data_status=not_published 必须填写 evidence 说明")

                obj, created, _changed = save_deal_with_history(
                    lookup={
                        "period_start": row["period_start"].strip(),
                        "period_end": row["period_end"].strip(),
                        "district": row["district"].strip(),
                        "house_type": row["house_type"].strip(),
                        "stage": row["stage"].strip(),
                    },
                    defaults={
                        "period_label": row["period_label"].strip(),
                        "deal_count": deal_count,
                        "deal_area": deal_area,
                        "avg_price": avg_price,
                        "unit": (row.get("unit") or "").strip(),
                        "data_status": status,
                        "evidence": evidence,
                        "source_url": row["source_url"].strip(),
                    },
                )
                inserted += 1 if created else 0
                updated += 0 if created else 1
        CrawlLog.objects.create(
            period_label="manual", period_start="", period_end="", source_url=str(csv_path.name),
            status=CrawlLog.STATUS_SUCCESS, record_count=inserted + updated, started_at=timezone.now(), finished_at=timezone.now(),
        )
        self.stdout.write(self.style.SUCCESS(f"人工录入完成：新增 {inserted} 条，更新 {updated} 条（data_status=manual/not_published）"))