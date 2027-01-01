from django.contrib import admin

from .models import CrawlLog, HouseTypeDimension, RawMonthlyDeal, RawMonthlyDealHistory


@admin.register(RawMonthlyDeal)
class RawMonthlyDealAdmin(admin.ModelAdmin):
    list_display = ("period_start", "district", "house_type", "stage", "deal_count", "deal_area", "data_status")
    list_filter = ("data_status", "district", "stage")
    search_fields = ("period_start", "district", "house_type")


@admin.register(RawMonthlyDealHistory)
class RawMonthlyDealHistoryAdmin(admin.ModelAdmin):
    list_display = ("captured_at", "change_type", "period_start", "district", "house_type", "stage", "deal_count", "deal_area")
    list_filter = ("change_type", "district", "stage")
    search_fields = ("period_start", "district", "house_type")


@admin.register(CrawlLog)
class CrawlLogAdmin(admin.ModelAdmin):
    list_display = ("period_label", "period_start", "status", "record_count", "started_at", "finished_at")
    list_filter = ("status",)


@admin.register(HouseTypeDimension)
class HouseTypeDimensionAdmin(admin.ModelAdmin):
    list_display = ("raw_term", "canonical_name", "caliber_note")
