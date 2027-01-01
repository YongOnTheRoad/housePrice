"""月度数据写入公共逻辑：更新当前表前先把旧版本归档，保证历史数据不丢失。"""
from __future__ import annotations

from django.db import transaction

from .models import RawMonthlyDeal, RawMonthlyDealHistory

# 参与“是否发生变化”比较、并写入历史快照的业务字段
VALUE_FIELDS = (
    "period_label",
    "deal_count",
    "deal_area",
    "avg_price",
    "unit",
    "data_status",
    "evidence",
    "source_url",
)


def snapshot(row: RawMonthlyDeal, change_type: str) -> RawMonthlyDealHistory:
    """把当前表一行复制成历史快照。"""
    return RawMonthlyDealHistory.objects.create(
        period_label=row.period_label,
        period_start=row.period_start,
        period_end=row.period_end,
        district=row.district,
        house_type=row.house_type,
        stage=row.stage,
        deal_count=row.deal_count,
        deal_area=row.deal_area,
        avg_price=row.avg_price,
        unit=row.unit,
        data_status=row.data_status,
        evidence=row.evidence,
        source_url=row.source_url,
        crawl_time=row.crawl_time,
        change_type=change_type,
    )


@transaction.atomic
def save_deal_with_history(*, lookup: dict, defaults: dict) -> tuple[RawMonthlyDeal, bool, bool]:
    """按唯一键写入，同时保留旧值。

    返回 (记录, 是否新建, 是否发生字段变更)。
    规则：
      - 新键：插入当前表并记一条 insert 历史快照；
      - 已存在且字段值有变化：先把旧值记 before_update 快照，再更新当前表并记 update 快照；
      - 已存在且字段值完全一致：不重复写历史，避免重复采集产生冗余。
    """
    obj = RawMonthlyDeal.objects.filter(**lookup).first()
    if obj is None:
        row = RawMonthlyDeal.objects.create(**lookup, **defaults)
        snapshot(row, RawMonthlyDealHistory.CHANGE_INSERT)
        return row, True, True

    if not any(getattr(obj, f) != defaults.get(f) for f in VALUE_FIELDS if f in defaults):
        return obj, False, False

    # 先把被替换的旧值完整留档，再更新当前表，最后把新值也记入历史（只增不删）
    snapshot(obj, RawMonthlyDealHistory.CHANGE_BEFORE_UPDATE)
    for field in VALUE_FIELDS:
        if field in defaults:
            setattr(obj, field, defaults[field])
    obj.save()
    snapshot(obj, RawMonthlyDealHistory.CHANGE_UPDATE)
    return obj, False, True
