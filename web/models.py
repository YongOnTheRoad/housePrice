from django.db import models
from django.utils import timezone


class HouseTypeDimension(models.Model):
    """房屋类型查询映射表：原始用词 -> 展示/检索口径（只用于查询，不改原始字段）。"""

    raw_term = models.CharField("平台原文用词", max_length=20, unique=True)
    canonical_name = models.CharField("归并口径", max_length=20)
    caliber_note = models.CharField("口径说明", max_length=200, blank=True, default="")

    class Meta:
        db_table = "dim_house_type"
        verbose_name = "房屋类型映射"
        verbose_name_plural = "房屋类型映射"

    def __str__(self) -> str:
        return f"{self.raw_term} -> {self.canonical_name}"


class RawMonthlyDeal(models.Model):
    """原始月度成交/供应数据（REQ-001 采集层）。"""

    STATUS_OK = "ok"
    STATUS_NOT_PUBLISHED = "not_published"
    STATUS_MANUAL = "manual"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_OK, "采集成功"),
        (STATUS_NOT_PUBLISHED, "平台未公布"),
        (STATUS_MANUAL, "人工录入"),
        (STATUS_FAILED, "采集失败"),
    ]

    period_label = models.CharField("统计阶段", max_length=20)          # 如 4-4、1-2
    period_start = models.CharField("起始月", max_length=7)             # YYYY-MM
    period_end = models.CharField("结束月", max_length=7)               # YYYY-MM
    district = models.CharField("区域", max_length=20)                  # 12 区 + 全市
    house_type = models.CharField("房屋类型（原文）", max_length=20)    # 商品房/商品住宅/商业办公/车位储藏室/二手房/二手住宅
    stage = models.CharField("阶段", max_length=10)                     # 供应 / 成交
    deal_count = models.IntegerField("套数（套）", null=True, blank=True)
    deal_area = models.DecimalField("面积（万m2）", max_digits=12, decimal_places=2, null=True, blank=True)
    avg_price = models.DecimalField("均价（元/㎡）", max_digits=12, decimal_places=2, null=True, blank=True)
    unit = models.CharField("单位说明", max_length=40, blank=True, default="")
    data_status = models.CharField("数据状态", max_length=20, choices=STATUS_CHOICES, default=STATUS_OK)
    evidence = models.TextField("原文依据句", blank=True, default="")
    source_url = models.CharField("来源URL", max_length=500)
    crawl_time = models.DateTimeField("采集时间", auto_now_add=True)

    class Meta:
        db_table = "raw_monthly_deal"
        verbose_name = "月度成交原始数据"
        verbose_name_plural = "月度成交原始数据"
        constraints = [
            models.UniqueConstraint(
                fields=["period_start", "period_end", "district", "house_type", "stage"],
                name="uniq_deal_period_district_type_stage",
            ),
        ]
        indexes = [
            models.Index(fields=["district", "house_type"]),
        ]

    def __str__(self) -> str:
        return f"{self.period_start}~{self.period_end} {self.district} {self.house_type} {self.stage}"


class CrawlLog(models.Model):
    """采集日志：每次抓取的阶段、状态、异常原因。"""

    STATUS_SUCCESS = "success"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_SUCCESS, "成功"),
        (STATUS_FAILED, "失败"),
    ]

    period_label = models.CharField("统计阶段", max_length=20)
    period_start = models.CharField("起始月", max_length=7)
    period_end = models.CharField("结束月", max_length=7)
    source_url = models.CharField("来源URL", max_length=500, blank=True, default="")
    status = models.CharField("状态", max_length=10, choices=STATUS_CHOICES)
    retry_count = models.IntegerField("重试次数", default=0)
    record_count = models.IntegerField("写入记录数", default=0)
    error = models.TextField("异常原因", blank=True, default="")
    started_at = models.DateTimeField("开始时间")
    finished_at = models.DateTimeField("结束时间")

    class Meta:
        db_table = "crawl_log"
        verbose_name = "采集日志"
        verbose_name_plural = "采集日志"
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"{self.period_label} {self.status}"


class RawMonthlyDealHistory(models.Model):
    """月度数据历史版本：新增、更新前旧值、更新后新值全部追加留存，只增不删。"""

    CHANGE_BASELINE = "baseline"
    CHANGE_INSERT = "insert"
    CHANGE_BEFORE_UPDATE = "before_update"
    CHANGE_UPDATE = "update"
    CHANGE_TYPE_CHOICES = [
        (CHANGE_BASELINE, "基线快照"),
        (CHANGE_INSERT, "新增版本"),
        (CHANGE_BEFORE_UPDATE, "更新前旧值"),
        (CHANGE_UPDATE, "更新后新值"),
    ]

    period_label = models.CharField("统计阶段", max_length=20)
    period_start = models.CharField("起始月", max_length=7)
    period_end = models.CharField("结束月", max_length=7)
    district = models.CharField("区域", max_length=20)
    house_type = models.CharField("房屋类型（原文）", max_length=20)
    stage = models.CharField("阶段", max_length=10)
    deal_count = models.IntegerField("套数（套）", null=True, blank=True)
    deal_area = models.DecimalField("面积（万m2）", max_digits=12, decimal_places=2, null=True, blank=True)
    avg_price = models.DecimalField("均价（元/㎡）", max_digits=12, decimal_places=2, null=True, blank=True)
    unit = models.CharField("单位说明", max_length=40, blank=True, default="")
    data_status = models.CharField("数据状态", max_length=20)
    evidence = models.TextField("原文依据句", blank=True, default="")
    source_url = models.CharField("来源URL", max_length=500, blank=True, default="")
    crawl_time = models.DateTimeField("原记录采集时间", null=True, blank=True)
    captured_at = models.DateTimeField("入档时间", default=timezone.now, db_index=True)
    change_type = models.CharField("版本类型", max_length=20, choices=CHANGE_TYPE_CHOICES)

    class Meta:
        db_table = "raw_monthly_deal_history"
        verbose_name = "月度成交历史版本"
        verbose_name_plural = "月度成交历史版本"
        ordering = ["-captured_at", "-id"]
        indexes = [
            models.Index(fields=["period_start", "district", "house_type", "stage"]),
        ]

    def __str__(self) -> str:
        return f"[{self.change_type}] {self.period_start} {self.district} {self.house_type} {self.stage}"