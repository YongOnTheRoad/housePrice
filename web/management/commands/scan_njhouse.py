"""Django 管理命令：扫描南京网上房地产“市场行情”列表，生成来源索引与可追溯月份清单。

用法：
    python manage.py scan_njhouse

输出（写入 data/njhouse/）：
    raw_list_<今天>.json   接口原始记录归档（含 HTML 正文，供后续解析留档）
    source_index.json      文章索引：contentid / 标题 / 发布日期 / 类别 / period_label / period_start / period_end / url
    source_index.csv       同上的表格版，便于 Excel 查看
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from web import njhouse

OUT_DIR = Path(settings.BASE_DIR) / "data" / "njhouse"


class Command(BaseCommand):
    help = "扫描南京网上房地产市场行情栏目，生成来源索引（D2：AC-2 可追溯月份清单）"

    def handle(self, *args, **options):
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        today = njhouse.datetime.now().strftime("%Y%m%d")

        rows = njhouse.fetch_all_pages()
        raw_path = OUT_DIR / f"raw_list_{today}.json"
        raw_path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

        items = njhouse.build_index(rows)
        index = [njhouse.item_to_dict(x) for x in items]
        (OUT_DIR / "source_index.json").write_text(
            json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8"
        )

        with (OUT_DIR / "source_index.csv").open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(index[0].keys()) if index else [])
            writer.writeheader()
            writer.writerows(index)

        cov = njhouse.coverage_report(items)

        self.stdout.write(f"抓取篇数：{len(items)}（原始数据 -> {raw_path.name}）")
        for it in items:
            tag = {"monthly": "月度", "merged": "合并", "special": "特例", "unknown": "未识别"}[it.category]
            self.stdout.write(
                f"  [{tag}] {it.period_label or '-':<5} {it.release_time}  {it.title}  ({it.contentid})"
            )
        self.stdout.write("")
        self.stdout.write(f"最早可追溯月份：{cov['earliest']}    最新月份：{cov['latest']}")
        self.stdout.write(f"应覆盖 {cov.get('expected_count', 0)} 个月，实际覆盖 {cov.get('covered_count', 0)} 个月")
        self.stdout.write(f"缺失月份：{cov['missing'] or '无'}")
        self.stdout.write(f"非月度特例（不入月度序列）：{[x.title for x in cov['special']] or '无'}")
        self.stdout.write(f"未识别文章：{[x.title for x in cov['unknown']] or '无'}")