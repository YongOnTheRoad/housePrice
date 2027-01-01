"""REQ-001 南京网上房地产月度数据：数据统计页上下文构建。"""
from __future__ import annotations

import hashlib
import math
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import Count, Max
from django.utils import timezone

from .models import CrawlLog, RawMonthlyDeal, RawMonthlyDealHistory

# 与《001_字段与口径约定》一致的 12 区口径（采集层全采）
DISTRICTS = [
    "玄武区", "秦淮区", "建邺区", "鼓楼区", "栖霞区", "雨花台区",
    "江宁区", "浦口区", "六合区", "溧水区", "高淳区", "江北新区",
]

STATUS_LABELS = {
    RawMonthlyDeal.STATUS_OK: "采集成功",
    RawMonthlyDeal.STATUS_MANUAL: "人工录入",
    RawMonthlyDeal.STATUS_NOT_PUBLISHED: "平台未公布",
    RawMonthlyDeal.STATUS_FAILED: "采集失败",
}

# 新房供应月度明细列：(house_type, stage, 字段, 表头, 数值类型)
SUPPLY_COLUMNS = [
    ("商品房", "供应", "deal_area", "商品房供应面积（万㎡）", "area"),
    ("商品住宅", "供应", "deal_count", "商品住宅供应套数（套）", "count"),
    ("商品住宅", "供应", "deal_area", "商品住宅供应面积（万㎡）", "area"),
    ("商业办公", "供应", "deal_area", "商业办公供应面积（万㎡）", "area"),
    ("车位储藏室", "供应", "deal_area", "车位储藏室供应面积（万㎡）", "area"),
]

# 成交月度明细列：(house_type, stage, 字段, 表头, 数值类型)——平台持续公布的二手房/二手住宅指标
SALE_COLUMNS = [
    ("二手房", "成交", "deal_area", "二手房成交面积（万㎡）", "area"),
    ("二手住宅", "成交", "deal_count", "二手住宅成交套数（套）", "count"),
    ("二手住宅", "成交", "deal_area", "二手住宅成交面积（万㎡）", "area"),
]

# 新房成交指标：平台仅在 2025-01～2025-03 部分公布绝对值，单独成表，避免主表大量空列
NEW_HOME_SALE_COLUMNS = [
    ("商品房", "成交", "deal_area", "商品房成交面积（万㎡）", "area"),
    ("商品住宅", "成交", "deal_count", "商品住宅成交套数（套）", "count"),
    ("商品住宅", "成交", "deal_area", "商品住宅成交面积（万㎡）", "area"),
]

# 折线图定义：(标题, 颜色, house_type, stage, 字段, 数值类型)
CHART_DEFS = [
    ("全市二手房成交面积（万㎡）", "#2563eb", "二手房", "成交", "deal_area", "area"),
    ("全市二手住宅成交套数（套）", "#10b981", "二手住宅", "成交", "deal_count", "count"),
    ("全市商品住宅供应面积（万㎡）", "#f59e0b", "商品住宅", "供应", "deal_area", "area"),
    ("全市商品住宅供应套数（套）", "#8b5cf6", "商品住宅", "供应", "deal_count", "count"),
]

# SVG 画布参数（实际像素坐标，页面按宽度等比缩放）
CHART_W = 1200
CHART_H = 330
PAD_LEFT = 66
PAD_RIGHT = 28
PAD_TOP = 38
PAD_BOTTOM = 42


def _month_range(start: str, end: str) -> list[str]:
    sy, sm = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    out: list[str] = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        if m == 12:
            y, m = y + 1, 1
        else:
            m += 1
    return out


def _header_with_unit(label: str) -> str:
    """表头单位换行：'面积（万㎡）' -> '面积\\n（万㎡）'，避免单位被拆成 '（万' / '㎡）'。"""
    if "（" in label:
        name, unit = label.split("（", 1)
        return f"{name}\n（{unit}"
    return label


def _fmt_table(value: Any, kind: str) -> str:
    if value is None:
        return "—"
    if kind == "area":
        return f"{value:.2f}"
    return str(value)


def _fmt_short(value: float, kind: str) -> str:
    """折线图数据标签：面积四舍五入保留 1 位小数，套数取整。"""
    if kind == "count":
        return f"{value:,.0f}"
    return str(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _fmt_tick(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return f"{value:,.0f}"
    return f"{value:.1f}"


def _nice_step(raw: float) -> float:
    if raw <= 0:
        return 1.0
    exp = math.floor(math.log10(raw))
    base = 10 ** exp
    f = raw / base
    if f <= 1:
        m = 1
    elif f <= 2:
        m = 2
    elif f <= 2.5:
        m = 2.5
    elif f <= 5:
        m = 5
    else:
        m = 10
    return m * base


def _build_chart(
    period_starts: list[str],
    values: list[Any],
    kind: str,
    unit: str,
    color: str,
    title: str,
    derived_flags: list[bool] | None = None,
) -> dict[str, Any]:
    """构建带坐标轴、网格、数据点与数值标签的 SVG 折线图。

    derived_flags 为 True 的数据点（如由区级读图值汇总回填）用虚线线段与虚线描边圆点表示。
    """
    numeric = [(i, float(v)) for i, v in enumerate(values) if v is not None]
    empty = {
        "has_data": False, "width": CHART_W, "height": CHART_H,
        "title": title, "color": color, "unit": unit,
        "polylines": [], "derived_polylines": [], "dots": [], "y_ticks": [], "x_labels": [],
        "has_derived": False,
    }
    if not numeric:
        return empty

    n = len(values)
    plot_w = CHART_W - PAD_LEFT - PAD_RIGHT
    plot_h = CHART_H - PAD_TOP - PAD_BOTTOM
    step = _nice_step(max(v for _, v in numeric) / 4)
    y_max = step * math.ceil(max(v for _, v in numeric) / step)
    if y_max <= 0:
        y_max = step

    def x_of(i: int) -> float:
        if n <= 1:
            return PAD_LEFT + plot_w / 2
        return PAD_LEFT + i * plot_w / (n - 1)

    def y_of(v: float) -> float:
        return PAD_TOP + plot_h * (1 - v / y_max)

    tick_count = int(round(y_max / step))
    y_ticks = [
        {"y": round(y_of(i * step), 2), "label": _fmt_tick(i * step)}
        for i in range(tick_count + 1)
    ]
    x_labels = [
        {"x": round(x_of(i), 2), "text": ps[2:]}  # 24-05 这样短格式，30 个统计期都能显示
        for i, ps in enumerate(period_starts)
    ]

    normal_lines: list[str] = []
    derived_lines: list[str] = []
    dots: list[dict] = []
    prev: tuple[int, dict] | None = None
    has_derived = False
    for i, ps in enumerate(period_starts):
        v = values[i] if i < len(values) else None
        flags = derived_flags if derived_flags and len(derived_flags) == n else None
        if v is None:
            prev = None
            continue
        fv = float(v)
        x, y = x_of(i), y_of(fv)
        point = {"x": round(x, 2), "y": round(y, 2)}
        is_derived = bool(flags[i]) if flags else False
        has_derived = has_derived or is_derived
        if prev is not None:
            line_text = f"{prev[1]['x']},{prev[1]['y']} {point['x']},{point['y']}"
            if is_derived or prev[0]:
                derived_lines.append(line_text)
            else:
                normal_lines.append(line_text)
        prev = (is_derived, point)
        if i == 0 and n > 1:
            anchor, label_x = "start", x + 4
        elif i == n - 1 and n > 1:
            anchor, label_x = "end", x - 4
        else:
            anchor, label_x = "middle", x
        note = "（12区读图值汇总估算，约±5%）" if is_derived else ""
        dots.append({
            "x": round(x, 2),
            "y": round(y, 2),
            "label_x": round(label_x, 2),
            "anchor": anchor,
            "label_y": round(max(y - 10, 12), 2),
            "value_text": _fmt_short(fv, kind),
            "title": f"{ps}：{fv:g} {unit}{note}",
            "derived": is_derived,
        })

    return {
        "has_data": True,
        "width": CHART_W,
        "height": CHART_H,
        "plot_left": PAD_LEFT,
        "plot_right": CHART_W - PAD_RIGHT,
        "plot_top": PAD_TOP,
        "plot_bottom": CHART_H - PAD_BOTTOM,
        "title": title,
        "color": color,
        "unit": unit,
        "min": min(v for _, v in numeric),
        "max": max(v for _, v in numeric),
        "y_ticks": y_ticks,
        "x_labels": x_labels,
        "polylines": normal_lines,
        "derived_polylines": derived_lines,
        "has_derived": has_derived,
        "dots": dots,
    }


def get_data_version_info() -> dict[str, Any]:
    """REQ-001 数据版本签名：采集/人工导入/回填导致数据库变化后签名随之变化。

    页面轮询版本接口即可判断是否需要自动刷新；查询均为聚合查询，开销很小。
    """
    deal_agg = RawMonthlyDeal.objects.aggregate(n=Count("id"), last=Max("crawl_time"))
    hist_agg = RawMonthlyDealHistory.objects.aggregate(n=Count("id"), last=Max("captured_at"))
    log_agg = CrawlLog.objects.aggregate(n=Count("id"), last=Max("finished_at"))
    latest_period = (
        RawMonthlyDeal.objects.order_by("-period_start").values_list("period_start", flat=True).first() or ""
    )

    def _iso(value):
        if not value:
            return ""
        try:
            return timezone.localtime(value).isoformat() if timezone.is_aware(value) else value.isoformat()
        except Exception:
            return str(value)

    deals_last = _iso(deal_agg["last"])
    history_last = _iso(hist_agg["last"])
    logs_last = _iso(log_agg["last"])
    raw = "|".join(
        str(x)
        for x in [
            deal_agg["n"], deals_last,
            hist_agg["n"], history_last,
            log_agg["n"], logs_last,
            latest_period,
        ]
    )
    version = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    candidates = [v for v in (deal_agg["last"], hist_agg["last"], log_agg["last"]) if v]
    latest_dt = max(candidates) if candidates else None
    updated_at = ""
    if latest_dt:
        try:
            updated_at = (timezone.localtime(latest_dt) if timezone.is_aware(latest_dt) else latest_dt).strftime("%Y-%m-%d %H:%M")
        except Exception:
            updated_at = str(latest_dt)

    return {
        "version": version,
        "latest_period": latest_period,
        "updated_at": updated_at,
    }


def build_dashboard_context() -> dict[str, Any]:
    deals = list(RawMonthlyDeal.objects.all())

    total = len(deals)
    status_counter = Counter(d.data_status for d in deals)
    status_counts = {code: status_counter.get(code, 0) for code in STATUS_LABELS}
    city_deals = [d for d in deals if d.district == "全市"]
    district_deals = [d for d in deals if d.district != "全市"]
    city_count = len(city_deals)
    district_count = len(district_deals)
    valued_count = sum(1 for d in deals if d.deal_count is not None or d.deal_area is not None or d.avg_price is not None)

    # ---------------- 统计期与覆盖范围 ----------------
    period_index: dict[str, dict] = {}
    for d in deals:
        period_index.setdefault(
            d.period_start,
            {"period_start": d.period_start, "period_end": d.period_end, "period_label": d.period_label},
        )
    periods = sorted(period_index.values(), key=lambda x: x["period_start"])
    period_starts = [p["period_start"] for p in periods]
    period_record_counts = Counter(d.period_start for d in deals)

    coverage: dict[str, Any] = {
        "start": "—", "end": "—", "period_count": 0,
        "month_count": 0, "covered_count": 0, "missing": [],
    }
    if period_starts:
        start = min(period_starts)
        end = max(p["period_end"] for p in periods)
        all_months = _month_range(start, end)
        covered: set[str] = set()
        for p in periods:
            covered.update(_month_range(p["period_start"], p["period_end"]))
        missing = [m for m in all_months if m not in covered]
        coverage = {
            "start": start,
            "end": end,
            "period_count": len(periods),
            "month_count": len(all_months),
            "covered_count": len([m for m in all_months if m in covered]),
            "missing": missing,
        }

    # ---------------- 最新统计期全市数据 ----------------
    latest_period = periods[-1] if periods else None
    latest_rows = []
    if latest_period:
        stage_order = {"供应": 0, "成交": 1}
        type_order = {"商品房": 0, "商品住宅": 1, "商业办公": 2, "车位储藏室": 3, "二手房": 4, "二手住宅": 5}
        rows = [d for d in city_deals if d.period_start == latest_period["period_start"]]
        rows.sort(key=lambda d: (stage_order.get(d.stage, 9), type_order.get(d.house_type, 9), d.house_type))
        for d in rows:
            latest_rows.append({
                "house_type": d.house_type,
                "stage": d.stage,
                "deal_count": d.deal_count,
                "deal_area": d.deal_area,
                "avg_price": d.avg_price,
                "data_status": d.data_status,
                "status_label": STATUS_LABELS.get(d.data_status, d.data_status),
                "evidence": d.evidence,
            })

    # ---------------- 全市折线图（带数据点与数值标签） ----------------
    city_lookup = {(d.period_start, d.house_type, d.stage): d for d in city_deals}

    def series(house_type: str, stage: str, field: str) -> list[Any]:
        lookup = {
            d.period_start: getattr(d, field)
            for d in city_deals
            if d.house_type == house_type and d.stage == stage
        }
        return [lookup.get(ps) for ps in period_starts]

    charts = []
    for title, color, ht, stg, fld, kind in CHART_DEFS:
        unit = "万㎡" if kind == "area" else "套"
        derived_flags = []
        for ps in period_starts:
            rec = city_lookup.get((ps, ht, stg))
            val = getattr(rec, fld) if rec else None
            derived_flags.append(bool(rec is not None and val is not None and (rec.evidence or "").startswith("计算回填")))
        ch = _build_chart(
            period_starts, series(ht, stg, fld), kind, unit, color, title, derived_flags=derived_flags
        )
        charts.append(ch)

    # ---------------- 全市月度明细表（供应 / 成交） ----------------
    period_sources: dict[str, str] = {}
    for d in city_deals:
        if d.source_url and d.period_start not in period_sources:
            period_sources[d.period_start] = d.source_url

    def build_rows(columns: list[tuple]) -> list[dict]:
        out = []
        for p in reversed(periods):  # 最新在前
            values = []
            cells = []
            for ht, stg, fld, _label, kind in columns:
                d = city_lookup.get((p["period_start"], ht, stg))
                val = getattr(d, fld) if d else None
                text = _fmt_table(val, kind)
                derived = bool(d is not None and (d.evidence or "").startswith("计算回填"))
                values.append(text)
                cells.append({
                    "text": text,
                    "missing": val is None,
                    "derived": derived and val is not None,
                    "title": "由已有数据计算回填" if (derived and val is not None) else ("平台未公布" if val is None else "平台公布值"),
                })
            out.append({
                "period_start": p["period_start"],
                "period_end": p["period_end"],
                "period_label": p["period_label"],
                "values": values,
                "cells": cells,
                "records": period_record_counts.get(p["period_start"], 0),
                "source_url": period_sources.get(p["period_start"], ""),
            })
        return out

    supply_rows = []
    for p in reversed(periods):
        values = []
        cells = []
        component_areas: dict[str, Any] = {}
        total_area = None
        for ht, stg, fld, _label, kind in SUPPLY_COLUMNS:
            d = city_lookup.get((p["period_start"], ht, stg))
            val = getattr(d, fld) if d else None
            text = _fmt_table(val, kind)
            derived = bool(d is not None and (d.evidence or "").startswith("计算回填"))
            values.append(text)
            cells.append({
                "text": text,
                "missing": val is None,
                "derived": derived and val is not None,
                "title": "由已有数据计算回填（残差口径）" if (derived and val is not None) else ("平台未公布" if val is None else "平台公布值"),
            })
            if fld == "deal_area":
                if ht == "商品房":
                    total_area = val
                elif ht in ("商品住宅", "商业办公", "车位储藏室"):
                    component_areas[ht] = val
        subtotal_text = "—"
        diff_text = "—"
        if len(component_areas) == 3 and all(v is not None for v in component_areas.values()):
            subtotal = sum(Decimal(str(v)) for v in component_areas.values())
            subtotal_text = f"{subtotal:.2f}"
            if total_area is not None:
                diff = subtotal - Decimal(str(total_area))
                diff_text = "0.00" if diff == 0 else f"{diff:+.2f}"
        supply_rows.append({
            "period_start": p["period_start"],
            "period_end": p["period_end"],
            "period_label": p["period_label"],
            "values": values,
            "cells": cells,
            "subtotal": subtotal_text,
            "diff": diff_text,
            "records": period_record_counts.get(p["period_start"], 0),
            "source_url": period_sources.get(p["period_start"], ""),
        })
    sale_rows = build_rows(SALE_COLUMNS)

    # 新房成交仅少数月份有绝对值：只列有数据的统计期（最新在前）
    new_home_sale_rows = []
    for p in reversed(periods):
        values = []
        has_value = False
        for ht, stg, fld, _label, kind in NEW_HOME_SALE_COLUMNS:
            d = city_lookup.get((p["period_start"], ht, stg))
            val = getattr(d, fld) if d else None
            if val is not None:
                has_value = True
            values.append(_fmt_table(val, kind))
        if has_value:
            new_home_sale_rows.append({
                "period_start": p["period_start"],
                "period_end": p["period_end"],
                "period_label": p["period_label"],
                "values": values,
                "source_url": period_sources.get(p["period_start"], ""),
            })

    supply_column_labels = [_header_with_unit(c[3]) for c in SUPPLY_COLUMNS]
    sale_column_labels = [_header_with_unit(c[3]) for c in SALE_COLUMNS]
    new_home_sale_column_labels = [_header_with_unit(c[3]) for c in NEW_HOME_SALE_COLUMNS]

    # ---------------- 各区二手住宅成交套数明细表（直接给数值） ----------------
    district_lookup = {(d.district, d.period_start): d for d in district_deals}
    city_secondhand = {
        d.period_start: d
        for d in city_deals
        if d.house_type == "二手住宅" and d.stage == "成交"
    }
    district_rows = []
    for p in reversed(periods):
        cells = []
        for dist in DISTRICTS:
            d = district_lookup.get((dist, p["period_start"]))
            value = d.deal_count if d is not None else None
            cells.append({
                "district": dist,
                "text": str(value) if value is not None else "—",
                "missing": value is None,
                "status_label": (STATUS_LABELS.get(d.data_status, d.data_status) if d else "尚未录入"),
            })
        city_row = city_secondhand.get(p["period_start"])
        city_value = city_row.deal_count if city_row is not None else None
        city_derived = bool(city_row is not None and (city_row.evidence or "").startswith("计算回填"))
        district_rows.append({
            "period_start": p["period_start"],
            "period_end": p["period_end"],
            "period_label": p["period_label"],
            "cells": cells,
            "city_value": str(city_value) if city_value is not None else "—",
            "city_missing": city_value is None,
            "city_derived": city_derived,
            "no_district_chart": p["period_start"] == "2024-07",
            "suspicious_chart": p["period_start"] == "2024-11",
            "is_latest": bool(latest_period and p["period_start"] == latest_period["period_start"]),
            "source_url": period_sources.get(p["period_start"], ""),
        })

    dcounter = Counter(d.data_status for d in district_deals)
    district_stats = {
        "expected": len(DISTRICTS) * len(periods),
        "manual": dcounter.get(RawMonthlyDeal.STATUS_MANUAL, 0),
        "not_published": dcounter.get(RawMonthlyDeal.STATUS_NOT_PUBLISHED, 0),
        "filled": len(district_deals),
    }
    district_stats["missing"] = district_stats["expected"] - district_stats["filled"]

    return {
        "total": total,
        "city_count": city_count,
        "district_count": district_count,
        "valued_count": valued_count,
        "status_counts": status_counts,
        "coverage": coverage,
        "latest_period": latest_period,
        "latest_source_url": period_sources.get(latest_period["period_start"], "") if latest_period else "",
        "latest_rows": latest_rows,
        "charts": charts,
        "supply_column_labels": supply_column_labels,
        "supply_rows": supply_rows,
        "sale_column_labels": sale_column_labels,
        "sale_rows": sale_rows,
        "new_home_sale_column_labels": new_home_sale_column_labels,
        "new_home_sale_rows": new_home_sale_rows,
        "new_home_sale_missing_count": max(len(periods) - len(new_home_sale_rows), 0),
        "district_columns": DISTRICTS,
        "district_rows": district_rows,
        "district_stats": district_stats,
    }
