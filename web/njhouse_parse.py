"""南京网上房地产《南京房地产市场分析》正文解析器（第一版，仅全市级指标）。

设计原则：
- 只抽“正文文字里明确写出的全市级数字”，区级数据只存在于图片里，由人工读图录入，不在此处猜测。
- house_type 保留平台原文用词（商品房 / 商品住宅 / 商业办公 / 车位储藏室 / 二手房 / 二手住宅），不翻译。
- 每个数字附原文句子 evidence，便于回溯核对。
- 面积按平台原文单位存“万m2”；套数统一换算为“套”（原文“1.38万套” -> 13800 套）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from decimal import Decimal, InvalidOperation
from typing import Optional

# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------


def html_to_text(html: str) -> str:
    """HTML -> 纯文本：图片替换为空格、去标签、压缩空白。"""
    t = re.sub(r"<img[^>]*>", " ", html or "", flags=re.I)
    t = re.sub(r"<br\s*/?>|</p>|</div>", "。", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = t.replace("&nbsp;", " ").replace("&amp;", "&")
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r"\s*\n\s*", " ", t)
    return t.strip()


def _sentence_of(text: str, start: int, end: int) -> str:
    """截取匹配片段所在的整句（以句号/分号切分），作为 evidence。"""
    left = max(text.rfind("。", 0, start), text.rfind("；", 0, start)) + 1
    right_candidates = [i for i in (text.find("。", end), text.find("；", end)) if i != -1]
    right = min(right_candidates) + 1 if right_candidates else len(text)
    return text[left:right].strip()[:300]


def _to_decimal(s: str) -> Optional[Decimal]:
    try:
        return Decimal(s)
    except (InvalidOperation, TypeError):
        return None


def _wan_tao_to_tao(s: str) -> Optional[int]:
    """'1.38'（万套）-> 13800（套）。"""
    d = _to_decimal(s)
    if d is None:
        return None
    return int((d * Decimal("10000")).to_integral_value())


@dataclass
class ParsedRecord:
    district: str          # 固定“全市”
    house_type: str        # 平台原文用词
    stage: str             # 供应 / 成交
    deal_count: Optional[int]
    deal_area: Optional[Decimal]   # 万m2（平台原文单位）
    avg_price: Optional[Decimal]   # 元/㎡，正文一般没有绝对均价，留空
    unit: str
    evidence: str
    rule_id: str
    data_status: str = "ok"        # ok / not_published


# ---------------------------------------------------------------------------
# 抽取规则
# ---------------------------------------------------------------------------

# (rule_id, house_type, stage, 正则, 取值组定义)
# 取值组定义：dict 字段名 -> (group_index, 转换函数)
_RULES: list[tuple] = [
    # 商品房供应-面积（2025-03 起新格式）
    ("商品房供应面积A", "商品房", "供应", r"全市商品房(?:上市|有)\d+个(?:商品房)?项目(?:申请上市)?[，,]?(?:共计|面积)([\d.]+)万m2", {"deal_area": (1, str)}),
    # 商品房供应-面积（2024-05 ~ 2025-02 旧格式：全市有N个商品房项目申请上市，共计X万m2）
    ("商品房供应面积B", "商品房", "供应", r"全市有\d+个商品房项目申请上市(?:销售)?[，,]共计([\d.]+)万m2", {"deal_area": (1, str)}),
    # 商品住宅供应-套数、面积（2024-08 起）
    ("商品住宅供应套数面积", "商品住宅", "供应", r"商品住宅项目\d+个[，,]上市(\d+)套、([\d.]+)万m2", {"deal_count": (1, int), "deal_area": (2, str)}),
    # 商品住宅供应-套数、面积（2024-05 旧格式：19个商品住宅项目，共1937套、24.59万m2）
    ("商品住宅供应套数面积B", "商品住宅", "供应", r"\d+个商品住宅项目[，,]共(\d+)套、([\d.]+)万m2", {"deal_count": (1, int), "deal_area": (2, str)}),
    # 商品住宅供应-仅面积（老格式）
    ("商品住宅供应面积B", "商品住宅", "供应", r"商品住宅项目\d+个[，,]上市([\d.]+)万m2(?!、)", {"deal_area": (1, str)}),
    # 商品住宅供应-面积/套数（2024-06 拆成两句：15个为商品住宅项目，共计29.17万m2；全市商品住宅上市2227套）
    ("商品住宅供应面积C", "商品住宅", "供应", r"\d+个为商品住宅项目[，,]共计([\d.]+)万m2", {"deal_area": (1, str)}),
    ("商品住宅供应套数C", "商品住宅", "供应", r"全市商品住宅上市(\d+)套", {"deal_count": (1, int)}),
    # 商业办公供应-面积
    ("商业办公供应面积", "商业办公", "供应", r"商业办公(?:上市)?项目\d+个[，、](?:上市)?([\d.]+)万m2", {"deal_area": (1, str)}),
    # 商业办公供应-面积（2024-05 旧格式；2024-06 原文简称“商办”，按商业办公归集）
    ("商业办公供应面积B", "商业办公", "供应", r"\d+个商业办公项目[，,]共计([\d.]+)万m2", {"deal_area": (1, str)}),
    ("商业办公供应面积C", "商业办公", "供应", r"\d+个为商办项目[，,]共计([\d.]+)万m2", {"deal_area": (1, str)}),
    # 车位储藏室供应-面积
    ("车位储藏室供应面积", "车位储藏室", "供应", r"车位储藏室上市项目\d+个、(?:上市)?([\d.]+)万m2", {"deal_area": (1, str)}),
    # 商品房成交-网签面积（2025 年初老格式）
    ("商品房成交网签面积", "商品房", "成交", r"商品房网签成交面积([\d.]+)万m2", {"deal_area": (1, str)}),
    # 商品住宅成交-套数、面积（2025 年初老格式）
    ("商品住宅成交套数面积", "商品住宅", "成交", r"商品住宅成交套数和面积分别为(\d+)套、([\d.]+)万m2", {"deal_count": (1, int), "deal_area": (2, str)}),
    # 商品住宅成交-仅套数（2025-03：商品住宅成交2921套，原文无面积）
    ("商品住宅成交套数", "商品住宅", "成交", r"商品住宅成交(\d+)套", {"deal_count": (1, int)}),
    # 二手房成交-网签面积（新格式）
    ("二手房成交网签面积A", "二手房", "成交", r"全市二手房网签面积([\d.]+)万m2", {"deal_area": (1, str)}),
    # 二手房成交-成交面积（老格式）
    ("二手房成交面积B", "二手房", "成交", r"全市二手房成交([\d.]+)万m2", {"deal_area": (1, str)}),
    # 二手住宅成交-面积 + 万套（新格式，两条规则按同口径取）
    ("二手住宅成交面积新", "二手住宅", "成交", r"二手住宅(?:交易)?成交面积([\d.]+)万m2（([\d.]+)万套）", {"deal_area": (1, str), "deal_count": (2, _wan_tao_to_tao)}),
    # 二手住宅成交-面积 + 万套（2026-11 表述：成交99.02万m2、1.08万套）
    ("二手住宅成交面积新B", "二手住宅", "成交", r"二手住宅(?:交易)?成交([\d.]+)万m2[、，,](\d+(?:\.\d+)?)万套", {"deal_area": (1, str), "deal_count": (2, _wan_tao_to_tao)}),
    # 二手住宅成交-面积 + 万套（无“面积”二字、括号写法：成交99.02万m2（1.08万套））
    ("二手住宅成交面积新C", "二手住宅", "成交", r"二手住宅(?:交易)?成交([\d.]+)万m2（(\d+(?:\.\d+)?)万套）", {"deal_area": (1, str), "deal_count": (2, _wan_tao_to_tao)}),
    # 二手住宅成交-面积 + 整数套数（2025-03：110.2万m2（12022套））
    ("二手住宅成交面积套数", "二手住宅", "成交", r"二手住宅(?:交易)?成交面积([\d.]+)万m2（(\d+)套）", {"deal_area": (1, str), "deal_count": (2, int)}),
    # 二手住宅成交-套数 + 面积（2024 年老格式：9997套、成交面积92.2万m2）
    ("二手住宅成交套数面积旧", "二手住宅", "成交", r"二手住宅交易(\d+)套（日均\d+套），成交面积([\d.]+)万m2", {"deal_count": (1, int), "deal_area": (2, str)}),
]


def parse_article(html: str) -> list[ParsedRecord]:
    """解析一篇文章正文，返回全市级指标记录（按 house_type + stage 合并成行）。"""
    text = html_to_text(html)
    # 先抽成 (house_type, stage) -> 指标、证据、规则
    grouped: dict[tuple[str, str], dict] = {}
    for rule_id, house_type, stage, pattern, groups in _RULES:
        m = re.search(pattern, text)
        if not m:
            continue
        key = (house_type, stage)
        target = grouped.setdefault(
            key,
            {
                "deal_count": None,
                "deal_area": None,
                "avg_price": None,
                "evidence": _sentence_of(text, m.start(), m.end()),
                "rule_ids": [],
            },
        )
        for field, (gidx, conv) in groups.items():
            raw = m.group(gidx)
            if target[field] is not None:
                continue  # 先命中的规则优先
            if conv is str:
                target[field] = _to_decimal(raw)
            else:
                target[field] = conv(raw)
        target["rule_ids"].append(rule_id)

    out: list[ParsedRecord] = []
    for (house_type, stage), v in grouped.items():
        if v["deal_count"] is None and v["deal_area"] is None and v["avg_price"] is None:
            continue
        out.append(
            ParsedRecord(
                district="全市",
                house_type=house_type,
                stage=stage,
                deal_count=v["deal_count"],
                deal_area=v["deal_area"],
                avg_price=v["avg_price"],
                unit="套 / 万m2（面积按原文万m2）",
                evidence=v["evidence"],
                rule_id=",".join(v["rule_ids"]),
            )
        )
    # 缺失如实记录：正文提到二手住宅但通篇未给出绝对套数/面积（如 2024-11 ~ 2025-02），
    # 登记一条 not_published 记录，避免“整行缺失”被误读为漏采。
    if ("二手住宅", "成交") not in grouped and "二手住宅" in text:
        # 优先用“二手住宅成交套数”所在的定性描述句作 evidence，避免只取到图片说明
        m = re.search(r"二手住宅[^。；]{0,20}成交套数", text) or re.search("二手住宅", text)
        out.append(
            ParsedRecord(
                district="全市",
                house_type="二手住宅",
                stage="成交",
                deal_count=None,
                deal_area=None,
                avg_price=None,
                unit="套 / 万m2（面积按原文万m2）",
                evidence="平台未公布全市二手住宅成交套数/面积（正文仅有定性描述）：" + _sentence_of(text, m.start(), m.end()),
                rule_id="二手住宅成交未公布",
                data_status="not_published",
            )
        )
    # 固定输出顺序
    order = {"商品房": 0, "商品住宅": 1, "商业办公": 2, "车位储藏室": 3, "二手房": 4, "二手住宅": 5}
    out.sort(key=lambda r: (order.get(r.house_type, 9), r.stage))
    return out


def record_to_dict(r: ParsedRecord) -> dict:
    d = asdict(r)
    d["deal_area"] = float(d["deal_area"]) if d["deal_area"] is not None else None
    d["avg_price"] = float(d["avg_price"]) if d["avg_price"] is not None else None
    return d