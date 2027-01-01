"""Django 管理命令：回填可由已有数据计算得到的全市级指标。

当前包含两类可计算回填：
  1. 全市二手住宅成交套数：该统计期 12 个区都有二手住宅成交套数（deal_count）时，
     全市套数 = 12 区套数之和（data_status=manual，区级为人工读图值，约 ±5%）；
  2. 车位储藏室供应面积（旧版式未单列该项的月份）：商品房供应面积 − 商品住宅供应面积
     − 商业办公供应面积 = 车位储藏室供应面积（残差口径，原值均来自平台正文）。

所有回填均通过 save_deal_with_history 写入，旧值与新值都进入历史表；重复执行不会重复写历史。

用法：
    python manage.py backfill_derived_city
    python manage.py backfill_derived_city --dry-run
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from django.core.management.base import BaseCommand

from web.deal_store import save_deal_with_history
from web.models import RawMonthlyDeal
from web.req001 import DISTRICTS


class Command(BaseCommand):
    help = "回填可由已有数据计算得到的全市二手住宅成交套数与旧版式车位储藏室供应面积"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="只打印将回填的内容，不写库",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        city_rows = RawMonthlyDeal.objects.filter(
            district="全市", house_type="二手住宅", stage="成交", deal_count__isnull=True
        ).order_by("period_start")

        filled = 0
        for city in city_rows:
            district_rows = list(
                RawMonthlyDeal.objects.filter(
                    period_start=city.period_start,
                    period_end=city.period_end,
                    district__in=DISTRICTS,
                    house_type="二手住宅",
                    stage="成交",
                )
            )
            by_district = {r.district: r for r in district_rows}
            missing = [d for d in DISTRICTS if d not in by_district or by_district[d].deal_count is None]
            if missing:
                self.stdout.write(
                    f"[跳过] {city.period_start}：{len(missing)} 个区缺套数（{','.join(missing[:3])}…）"
                )
                continue

            parts = " + ".join(f"{d}{by_district[d].deal_count}" for d in DISTRICTS)
            total = sum(by_district[d].deal_count for d in DISTRICTS)
            old_evidence = (city.evidence or "").strip()
            derived_note = (
                f"计算回填：由当期 12 区二手住宅成交套数读图值汇总得出（{parts} = {total} 套）。"
                "区级为人工读图估算（单区约 ±5%），合计为估算口径；原平台正文未公布全市绝对值。"
            )
            evidence = derived_note
            if old_evidence and old_evidence not in derived_note:
                evidence = f"{derived_note} 原记录：{old_evidence}"
            if city.period_start == "2024-11":
                evidence += " 注意：平台 2024-11 区级配图疑与 2024-10 重复，该期汇总值继承此异常，仅供参考。"

            if dry_run:
                self.stdout.write(
                    f"[将回填] {city.period_start} 全市二手住宅成交套数 = {total}（12 区：{parts}）"
                )
                continue

            _, created, changed = save_deal_with_history(
                lookup={
                    "period_start": city.period_start,
                    "period_end": city.period_end,
                    "district": "全市",
                    "house_type": "二手住宅",
                    "stage": "成交",
                },
                defaults={
                    "deal_count": total,
                    "data_status": RawMonthlyDeal.STATUS_MANUAL,
                    "evidence": evidence,
                },
            )
            filled += 1
            self.stdout.write(
                f"[已回填] {city.period_start} 全市二手住宅成交套数 = {total}（created={created}, changed={changed}）"
            )

        if dry_run:
            self.stdout.write(f"预演完成：{len(city_rows)} 条待检查记录（全市二手住宅成交套数）。")
        else:
            self.stdout.write(f"完成：回填 {filled} 条全市二手住宅成交套数。")

        self._backfill_parking(dry_run)

    def _backfill_parking(self, dry_run: bool) -> None:
        """旧版式未单列车位储藏室：用商品房 − 商品住宅 − 商业办公倒算残差。"""
        totals = RawMonthlyDeal.objects.filter(
            district="全市", house_type="商品房", stage="供应", deal_area__isnull=False
        ).order_by("period_start")
        filled = 0
        checked = 0
        for total_row in totals:
            existing = RawMonthlyDeal.objects.filter(
                period_start=total_row.period_start,
                period_end=total_row.period_end,
                district="全市",
                house_type="车位储藏室",
                stage="供应",
            ).first()
            if existing is not None and existing.deal_area is not None:
                continue

            def area(house_type: str):
                r = RawMonthlyDeal.objects.filter(
                    period_start=total_row.period_start,
                    period_end=total_row.period_end,
                    district="全市",
                    house_type=house_type,
                    stage="供应",
                ).first()
                return r.deal_area if r else None

            res_area = area("商品住宅")
            office_area = area("商业办公")
            if res_area is None or office_area is None:
                continue
            checked += 1
            total_area = total_row.deal_area
            residual = (Decimal(str(total_area)) - Decimal(str(res_area)) - Decimal(str(office_area))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            evidence = (
                f"计算回填：车位储藏室供应面积 = 商品房供应面积 {total_area} − 商品住宅供应面积 {res_area} "
                f"− 商业办公供应面积 {office_area} = {residual} 万m2。"
                "平台旧版式仅列商品房、商品住宅、商业办公，未单列车位储藏室，按残差口径倒算；原值均取自平台正文。"
            )
            if dry_run:
                self.stdout.write(
                    f"[将回填] {total_row.period_start} 车位储藏室供应面积 = {residual}"
                    f"（{total_area} − {res_area} − {office_area}）"
                )
                continue

            _, created, changed = save_deal_with_history(
                lookup={
                    "period_start": total_row.period_start,
                    "period_end": total_row.period_end,
                    "district": "全市",
                    "house_type": "车位储藏室",
                    "stage": "供应",
                },
                defaults={
                    "period_label": total_row.period_label,
                    "deal_area": residual,
                    "unit": total_row.unit or "万m2",
                    "data_status": RawMonthlyDeal.STATUS_MANUAL,
                    "evidence": evidence,
                    "source_url": total_row.source_url,
                },
            )
            filled += 1
            self.stdout.write(
                f"[已回填] {total_row.period_start} 车位储藏室供应面积 = {residual}"
                f"（created={created}, changed={changed}）"
            )

        if dry_run:
            self.stdout.write(f"预演完成：{checked} 条车位储藏室供应面积可倒算。")
        else:
            self.stdout.write(f"完成：回填 {filled} 条车位储藏室供应面积。")
