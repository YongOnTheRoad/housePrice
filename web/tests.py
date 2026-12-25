"""REQ-001 核心用例测试：解析器、校验点、异常不阻断、重试告警、人工兜底。"""
import tempfile
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from web import njhouse, njhouse_parse
from web.models import CrawlLog, RawMonthlyDeal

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