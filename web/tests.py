"""REQ-001 核心用例测试：解析器、校验点、异常不阻断、重试告警、人工兜底。"""
import tempfile
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from web import njhouse, njhouse_parse
from web.models import CrawlLog, RawMonthlyDeal, RawMonthlyDealHistory

APRIL_HTML = (
    "<p>4月，全市商品房上市38个项目，面积46.01万m2。其中：商品住宅项目27个，上市2792套、36.96万m2；"
    "商业办公上市项目3个、2.39万m2；车位储藏室上市项目11个、6.67万m2。</p>"
    "<p>全市二手房网签面积135.48万m2，其中二手住宅交易成交面积125.85万m2（1.38万套）。</p>"
)
BAD_HTML = "<p>页面改版后这里没有任何数字。</p>"


def _fake_rows():
    return [
        {"id": "good0001", "title": "2026年4月南京房地产市场分析", "releaseTime": "2026-05-21 00:00:00", "content": APRIL_HTML},
        {"id": "bad00002", "title": "2026年3月南京房地产市场分析", "releaseTime": "2026-04-29 00:00:00", "content": BAD_HTML},
    ]


class ParseTitleTests(TestCase):
    def test_monthly_single(self):
        r = njhouse.parse_title("2026年4月南京房地产市场分析")
        self.assertEqual((r["category"], r["period_label"], r["period_start"]), ("monthly", "4-4", "2026-04"))

    def test_merged(self):
        r = njhouse.parse_title("2026年1—2月南京房地产市场分析")
        self.assertEqual((r["category"], r["period_label"], r["period_start"], r["period_end"]), ("merged", "1-2", "2026-01", "2026-02"))

    def test_special(self):
        r = njhouse.parse_title("2024年上半年南京房地产市场运行情况")
        self.assertEqual(r["category"], "special")


class ParserTests(TestCase):
    def test_ac4_checkpoint_values(self):
        recs = {(x.house_type, x.stage): x for x in njhouse_parse.parse_article(APRIL_HTML)}
        self.assertEqual(recs[("二手住宅", "成交")].deal_count, 13800)   # 1.38万套
        self.assertEqual(str(recs[("二手住宅", "成交")].deal_area), "125.85")
        self.assertEqual(str(recs[("二手房", "成交")].deal_area), "135.48")
        self.assertIsNone(recs[("二手房", "成交")].deal_count)

    def test_bad_page_returns_empty(self):
        self.assertEqual(njhouse_parse.parse_article(BAD_HTML), [])

    def test_old_supply_format_2024(self):
        """2024 旧版式：商品房/商品住宅/商业办公供应拆分写法能解析出来。"""
        html = (
            "<p>5月，全市有36个商品房项目申请上市销售，共计40.20万m2。其中，19个商品住宅项目，共1937套、24.59万m2；"
            "7个商业办公项目，共计5.08万m2。</p>"
        )
        recs = {(x.house_type, x.stage): x for x in njhouse_parse.parse_article(html)}
        self.assertEqual(str(recs[("商品房", "供应")].deal_area), "40.20")
        self.assertEqual((recs[("商品住宅", "供应")].deal_count, str(recs[("商品住宅", "供应")].deal_area)), (1937, "24.59"))
        self.assertEqual(str(recs[("商业办公", "供应")].deal_area), "5.08")

    def test_2025_03_second_hand_and_new_home_rows(self):
        """2025-03 原文“110.2万m2（12022套）”与“商品住宅成交2921套”应被解析，不能遗漏。"""
        html = (
            "<p>全市商品房上市37个项目，面积44.72万m2。其中：商品住宅项目27个，上市2521套、32.5万m2。</p>"
            "<p>其中，商品住宅成交2921套，同比增长21.8%。</p>"
            "<p>全市二手房网签面积118.01万m2；其中二手住宅交易成交面积110.2万m2（12022套），同比增长23.1%。</p>"
        )
        recs = {(x.house_type, x.stage): x for x in njhouse_parse.parse_article(html)}
        self.assertEqual((recs[("二手住宅", "成交")].deal_count, str(recs[("二手住宅", "成交")].deal_area)), (12022, "110.2"))
        self.assertEqual(recs[("商品住宅", "成交")].deal_count, 2921)

    def test_2026_11_secondhand_comma_format(self):
        """2026-11 原文：“其中二手住宅交易成交99.02万m2、1.08万套”应解析为面积 99.02、10800 套。"""
        html = "<p>11月，全市二手房网签面积112.25万m2，其中二手住宅交易成交99.02万m2、1.08万套。</p>"
        recs = {(x.house_type, x.stage): x for x in njhouse_parse.parse_article(html)}
        rec = recs[("二手住宅", "成交")]
        self.assertEqual(rec.deal_count, 10800)
        self.assertEqual(str(rec.deal_area), "99.02")
        self.assertEqual(rec.data_status, "ok")

    def test_second_hand_count_not_published_status(self):
        """原文只有二手住宅定性描述、无绝对值时，返回 not_published 占位记录。"""
        html = "<p>全市二手房网签面积108.48万m2。从网签成交环比变化看，8个区二手住宅成交套数环比增长。</p>"
        recs = njhouse_parse.parse_article(html)
        hit = [x for x in recs if (x.house_type, x.stage) == ("二手住宅", "成交")]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0].data_status, RawMonthlyDeal.STATUS_NOT_PUBLISHED)
        self.assertIsNone(hit[0].deal_count)
        self.assertIsNone(hit[0].deal_area)


class CrawlCommandTests(TestCase):
    def test_single_period_failure_does_not_block_others(self):
        with mock.patch("web.njhouse.fetch_all_pages", return_value=_fake_rows()):
            call_command("crawl_njhouse", "--all")
        # 好的一期成功入库并记日志
        self.assertEqual(RawMonthlyDeal.objects.filter(period_start="2026-04", data_status="ok").count(), 6)
        self.assertTrue(CrawlLog.objects.filter(period_start="2026-04", status=CrawlLog.STATUS_SUCCESS).exists())
        # 坏的一期失败留日志、不阻断
        fail = CrawlLog.objects.get(period_start="2026-03")
        self.assertEqual(fail.status, CrawlLog.STATUS_FAILED)
        self.assertIn("未解析出任何全市级指标", fail.error)

    def test_manual_csv_fallback(self):
        csv_text = (
            "period_label,period_start,period_end,district,house_type,stage,deal_count,deal_area,avg_price,unit,source_url,evidence\n"
            "4-4,2026-04,2026-04,建邺区,二手住宅,成交,890,,,套,https://www.njhouse.com.cn/xwzxDetail.html?contentid=x,人工读图估算\n"
        )
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "manual.csv"
            p.write_text(csv_text, encoding="utf-8-sig")
            call_command("crawl_njhouse", "--manual-csv", str(p))
        row = RawMonthlyDeal.objects.get(district="建邺区")
        self.assertEqual((row.data_status, row.deal_count), ("manual", 890))

    def test_manual_csv_not_published_row(self):
        """缺失项可通过 CSV 登记为 not_published（无数值，但必须有 evidence）。"""
        csv_text = (
            "period_label,period_start,period_end,district,house_type,stage,deal_count,deal_area,avg_price,unit,source_url,evidence,data_status\n"
            "7-7,2024-07,2024-07,玄武区,二手住宅,成交,,,,套,https://www.njhouse.com.cn/xwzxDetail.html?contentid=x,原文未见图《二手住宅网签成交面积情况（套）》,not_published\n"
        )
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "not_published.csv"
            p.write_text(csv_text, encoding="utf-8-sig")
            call_command("crawl_njhouse", "--manual-csv", str(p))
        row = RawMonthlyDeal.objects.get(district="玄武区", period_start="2024-07")
        self.assertEqual(row.data_status, RawMonthlyDeal.STATUS_NOT_PUBLISHED)
        self.assertIsNone(row.deal_count)
        self.assertIn("未见图", row.evidence)

    def test_fetch_failure_logged_and_escalated(self):
        """列表接口重试后仍失败：写 failed 日志并抛 CommandError（转人工）。"""
        with mock.patch("web.njhouse.fetch_all_pages", side_effect=RuntimeError("连接超时")):
            with self.assertRaises(CommandError) as ctx:
                call_command("crawl_njhouse", "--period", "2026-04")
        self.assertIn("转人工", str(ctx.exception))
        log = CrawlLog.objects.get(period_label="fetch_list")
        self.assertEqual(log.status, CrawlLog.STATUS_FAILED)
        self.assertIn("已重试 3 次", log.error)


class RetryPolicyTests(TestCase):
    def test_request_retries_three_times_then_raises(self):
        """单次请求失败最多重试 3 次后抛 RuntimeError。"""
        fake_session = mock.Mock()
        fake_session.post.side_effect = ConnectionError("boom")
        with mock.patch("web.njhouse.time.sleep"):
            with self.assertRaises(RuntimeError) as ctx:
                njhouse._post_json({"page.pageNumber": 1}, njhouse._Throttle(min_interval=0), session=fake_session)
        self.assertEqual(fake_session.post.call_count, njhouse.MAX_RETRIES)
        self.assertIn("已重试 3 次", str(ctx.exception))


class HistoryRetentionTests(TestCase):
    """旧数据保留不删：每次新增/更新都追加历史快照，重复采集同值不产生冗余。"""

    def _crawl_april_once(self):
        with mock.patch("web.njhouse.fetch_all_pages", return_value=_fake_rows()):
            call_command("crawl_njhouse", "--period", "2026-04")

    def test_insert_records_history_snapshot(self):
        self._crawl_april_once()
        self.assertEqual(RawMonthlyDealHistory.objects.filter(period_start="2026-04", change_type="insert").count(), 6)
        self.assertFalse(RawMonthlyDealHistory.objects.filter(change_type="before_update").exists())

    def test_repeat_crawl_same_value_adds_no_history(self):
        self._crawl_april_once()
        before = RawMonthlyDealHistory.objects.count()
        self._crawl_april_once()
        self.assertEqual(RawMonthlyDealHistory.objects.count(), before)

    def test_update_preserves_old_value_and_records_new(self):
        self._crawl_april_once()
        row = RawMonthlyDeal.objects.get(period_start="2026-04", district="全市", house_type="二手住宅", stage="成交")
        self.assertEqual((row.deal_count, str(row.deal_area)), (13800, "125.85"))

        new_html = APRIL_HTML.replace("1.38万套", "1.40万套").replace("125.85万m2", "127.60万m2")
        changed_rows = _fake_rows()
        changed_rows[0]["content"] = new_html
        with mock.patch("web.njhouse.fetch_all_pages", return_value=changed_rows):
            call_command("crawl_njhouse", "--period", "2026-04")

        row.refresh_from_db()
        self.assertEqual((row.deal_count, str(row.deal_area)), (14000, "127.60"))
        # 旧值仍在历史表中
        old = RawMonthlyDealHistory.objects.get(
            change_type="before_update", period_start="2026-04", district="全市", house_type="二手住宅", stage="成交"
        )
        self.assertEqual((old.deal_count, str(old.deal_area)), (13800, "125.85"))
        # 新值也作为 update 快照留存
        new = RawMonthlyDealHistory.objects.get(
            change_type="update", period_start="2026-04", district="全市", house_type="二手住宅", stage="成交"
        )
        self.assertEqual((new.deal_count, str(new.deal_area)), (14000, "127.60"))

    def test_manual_import_update_keeps_history(self):
        header = "period_label,period_start,period_end,district,house_type,stage,deal_count,deal_area,avg_price,unit,source_url,evidence\n"
        first = header + "4-4,2026-04,2026-04,建邺区,二手住宅,成交,890,,,套,https://example.test/x,人工读图估算\n"
        second = header + "4-4,2026-04,2026-04,建邺区,二手住宅,成交,910,,,套,https://example.test/x,人工读图估算修订\n"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "manual.csv"
            p.write_text(first, encoding="utf-8-sig")
            call_command("crawl_njhouse", "--manual-csv", str(p))
            p.write_text(second, encoding="utf-8-sig")
            call_command("crawl_njhouse", "--manual-csv", str(p))

        row = RawMonthlyDeal.objects.get(district="建邺区", period_start="2026-04")
        self.assertEqual(row.deal_count, 910)
        old = RawMonthlyDealHistory.objects.get(
            change_type="before_update", district="建邺区", period_start="2026-04"
        )
        self.assertEqual(old.deal_count, 890)
        new = RawMonthlyDealHistory.objects.get(change_type="update", district="建邺区", period_start="2026-04")
        self.assertEqual(new.deal_count, 910)

    def test_old_period_rows_not_deleted_by_new_crawl(self):
        RawMonthlyDeal.objects.create(
            period_label="1-1", period_start="2020-01", period_end="2020-01",
            district="全市", house_type="二手房", stage="成交", deal_area=10,
            data_status=RawMonthlyDeal.STATUS_OK, source_url="https://example.test/old",
        )
        self._crawl_april_once()
        self.assertTrue(RawMonthlyDeal.objects.filter(period_start="2020-01").exists())


class BackfillDerivedCityTests(TestCase):
    def test_backfill_city_count_from_districts_and_supply_residual(self):
        from decimal import Decimal
        from web.req001 import DISTRICTS

        city = RawMonthlyDeal.objects.create(
            period_label="2-2", period_start="2025-02", period_end="2025-02",
            district="全市", house_type="二手住宅", stage="成交",
            data_status=RawMonthlyDeal.STATUS_NOT_PUBLISHED, evidence="原文未公布绝对值",
            source_url="https://example.test/x",
        )
        for i, d in enumerate(DISTRICTS):
            RawMonthlyDeal.objects.create(
                period_label="2-2", period_start="2025-02", period_end="2025-02",
                district=d, house_type="二手住宅", stage="成交", deal_count=100 + i,
                data_status=RawMonthlyDeal.STATUS_MANUAL, evidence="读图估算",
                source_url="https://example.test/x",
            )
        for ht, area in [("商品房", "40.20"), ("商品住宅", "24.59"), ("商业办公", "5.08")]:
            RawMonthlyDeal.objects.create(
                period_label="5-5", period_start="2024-05", period_end="2024-05",
                district="全市", house_type=ht, stage="供应", deal_area=Decimal(area),
                data_status=RawMonthlyDeal.STATUS_OK, source_url="https://example.test/x",
            )

        call_command("backfill_derived_city")
        city.refresh_from_db()
        expected = sum(100 + i for i in range(len(DISTRICTS)))
        self.assertEqual(city.deal_count, expected)
        self.assertEqual(city.data_status, RawMonthlyDeal.STATUS_MANUAL)
        self.assertTrue(city.evidence.startswith("计算回填"))
        self.assertTrue(
            RawMonthlyDealHistory.objects.filter(
                district="全市", period_start="2025-02", change_type="update", deal_count=expected
            ).exists()
        )

        park = RawMonthlyDeal.objects.get(
            district="全市", period_start="2024-05", house_type="车位储藏室", stage="供应"
        )
        self.assertEqual(park.deal_area, Decimal("10.53"))
        self.assertEqual(park.data_status, RawMonthlyDeal.STATUS_MANUAL)
        self.assertTrue(park.evidence.startswith("计算回填"))

        # 幂等：重复执行不新增历史
        before = RawMonthlyDealHistory.objects.count()
        call_command("backfill_derived_city")
        self.assertEqual(RawMonthlyDealHistory.objects.count(), before)


class Req001DashboardTests(TestCase):
    def test_dashboard_renders_with_empty_database(self):
        resp = self.client.get(reverse("web:req001"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "南京网上房地产数据统计结果")
        self.assertNotContains(resp, "验收成果看板")
        self.assertEqual(resp.context["charts"][0]["has_data"], False)

    def test_dashboard_shows_statistics_data_from_database(self):
        with mock.patch("web.njhouse.fetch_all_pages", return_value=_fake_rows()):
            call_command("crawl_njhouse", "--period", "2026-04")
        resp = self.client.get(reverse("web:req001"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "2026-04")
        self.assertContains(resp, "13800")
        self.assertContains(resp, "125.85")
        self.assertContains(resp, "135.48")
        self.assertContains(resp, "全市月度供应数据明细")
        self.assertContains(resp, "全市月度成交数据明细")
        self.assertContains(resp, "南京各区二手住宅成交套数明细")
        charts = resp.context["charts"]
        self.assertEqual(len(charts), 4)
        self.assertTrue(all(c["has_data"] for c in charts))
        # 折线图数据点带数值标签
        self.assertIn("13,800", [d["value_text"] for d in charts[1]["dots"]])
        self.assertIn("135.5", [d["value_text"] for d in charts[0]["dots"]])
        self.assertEqual(resp.context["district_stats"]["expected"], 12)
        self.assertEqual(resp.context["district_stats"]["missing"], 12)
        # 供应明细的分项合计与尾差（原文四舍五入：36.96+2.39+6.67=46.02，合计 46.01）
        self.assertEqual(resp.context["supply_rows"][0]["subtotal"], "46.02")
        self.assertEqual(resp.context["supply_rows"][0]["diff"], "+0.01")

    def test_district_table_renders_numeric_values(self):
        self._write_manual_csv = (
            "period_label,period_start,period_end,district,house_type,stage,deal_count,deal_area,avg_price,unit,source_url,evidence\n"
            "4-4,2026-04,2026-04,建邺区,二手住宅,成交,890,,,套,https://example.test/x,人工读图估算\n"
        )
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "manual.csv"
            p.write_text(self._write_manual_csv, encoding="utf-8-sig")
            call_command("crawl_njhouse", "--manual-csv", str(p))
        resp = self.client.get(reverse("web:req001"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "890")
        row = resp.context["district_rows"][0]
        cell_map = dict(zip(resp.context["district_columns"], row["cells"]))
        self.assertEqual(cell_map["建邺区"]["text"], "890")
        self.assertFalse(cell_map["建邺区"]["missing"])
        self.assertEqual(cell_map["玄武区"]["text"], "—")
        self.assertEqual(row["city_value"], "—")

    def test_new_home_sale_values_split_to_own_table(self):
        RawMonthlyDeal.objects.create(
            period_label="2-2", period_start="2025-02", period_end="2025-02",
            district="全市", house_type="商品房", stage="成交", deal_area="31.18",
            data_status="ok", source_url="https://example.test/x",
        )
        RawMonthlyDeal.objects.create(
            period_label="2-2", period_start="2025-02", period_end="2025-02",
            district="全市", house_type="商品住宅", stage="成交", deal_count=1582, deal_area="19.30",
            data_status="ok", source_url="https://example.test/x",
        )
        resp = self.client.get(reverse("web:req001"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "新房成交数据（平台仅部分月份公布）")
        rows = resp.context["new_home_sale_rows"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["values"], ["31.18", "1582", "19.30"])
        self.assertEqual(resp.context["new_home_sale_missing_count"], 0)
        # 主成交明细表只保留二手房/二手住宅 3 列
        self.assertEqual(len(resp.context["sale_column_labels"]), 3)
        self.assertEqual(len(resp.context["sale_rows"][0]["values"]), 3)

    def test_index_links_to_req001(self):
        resp = self.client.get(reverse("web:index"))
        self.assertContains(resp, reverse("web:req001"))

    def test_dashboard_has_auto_refresh_and_version_endpoint(self):
        page = self.client.get(reverse("web:req001"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "自动更新已开启")
        self.assertContains(page, "爬虫任务完成后同步")
        self.assertContains(page, "req001-events-url")
        self.assertContains(page, "req001-version-url")
        self.assertNotContains(page, "setInterval(checkVersion")
        v1 = self.client.get(reverse("web:req001_version"))
        self.assertEqual(v1.status_code, 200)
        self.assertEqual(v1.json()["version"], page.context["data_version"])

        # 爬虫任务完成后 POST notify：返回最新版本并广播事件
        from web import refresh_hub
        q = refresh_hub.subscribe()
        try:
            notify = self.client.post(reverse("web:req001_notify"))
            self.assertEqual(notify.status_code, 200)
            self.assertTrue(notify.json()["ok"])
            self.assertEqual(notify.json()["version"], v1.json()["version"])
            event = q.get_nowait()
            self.assertEqual(event["version"], v1.json()["version"])
        finally:
            refresh_hub.unsubscribe(q)

        # 抓取任务写入新数据后，版本签名必须变化
        with mock.patch("web.njhouse.fetch_all_pages", return_value=_fake_rows()):
            call_command("crawl_njhouse", "--period", "2026-04")
        v2 = self.client.get(reverse("web:req001_version"))
        self.assertNotEqual(v2.json()["version"], v1.json()["version"])
        self.assertEqual(v2.json()["latest_period"], "2026-04")