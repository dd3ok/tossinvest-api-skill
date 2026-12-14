"""Test public link selection, page identity and displayed data without a browser."""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import public_page as pages


def plan(view, *args):
    return pages.page_plan(pages.parse_args(["--view", view, *args]))


class PublicViewTests(unittest.TestCase):
    def test_offline_plans_use_only_public_pages_and_explicit_controls(self):
        for view, suffix in pages.STOCK_VIEWS.items():
            obj = plan(view, "--code", "005930")
            self.assertEqual(obj["url"], pages.ORIGIN + "/stocks/A005930/" + suffix)
            self.assertNotIn("readAt", obj)
        quote = plan("news", "--code", "nvda", "--order-by", "relevant", "--limit", "3")
        self.assertEqual(
            quote,
            {
                "view": "news",
                "url": pages.ORIGIN + "/stocks/NVDA/news?menu=news",
                "orderBy": "relevant",
                "limit": 3,
                "controls": ["뉴스 · 공시", "뉴스", "관련도순"],
            },
        )
        for widget in ["sector-stocks", "sector-etfs", "sector-news"]:
            obj = plan(widget, "--tics-id", "87", "--nation", "us", "--page", "2")
            self.assertEqual(obj["url"], pages.ORIGIN + "/sector/87?nation=US")
            self.assertEqual(obj["page"], 2)
            self.assertEqual(obj["nation"], "US")
            self.assertEqual(obj["controls"][-1], "2")
            self.assertEqual("해외" in obj["controls"], widget != "sector-news")
        obj = plan(
            "financials", "--code", "A000660", "--statement", "cash-flow", "--period", "year"
        )
        self.assertEqual(obj["statement"], "cash-flow")
        self.assertEqual(obj["period"], "year")
        self.assertEqual(obj["controls"], ["종목정보", "재무", "현금흐름표", "연간"])
        self.assertEqual(plan("index-flow", "--code", "KGG01P")["page"], 1)

    def test_cli_runs_without_playwright_unless_read_is_requested(self):
        argv = ["public_page", "--view", "index", "--code", "SPX.CBI"]
        with (
            patch.object(sys, "argv", argv),
            patch.dict(sys.modules, {"playwright.sync_api": None}),
            patch.object(pages.api, "emit_output") as emit,
        ):
            self.assertEqual(pages.main(), 0)
            self.assertIn("/indices/SPX.CBI", emit.call_args.args[0])
            argv.append("--read")
            with self.assertRaisesRegex(RuntimeError, "Playwright"):
                pages.main()
            emit.assert_called_once()

    def test_invalid_identifiers_views_and_controls_never_start_browser(self):
        invalid = [
            ["quote", "--code", "../login"],
            ["news", "--code", "NVDA?auth=1"],
            ["filings", "--code", "https://elsewhere.test/"],
            ["financials", "--code", "NVDA", "--order-by", "latest"],
            ["index", "--code", "DJI.DJI"],
            ["index", "--code", "VWAP.KRW-OTHER"],
            ["index-flow", "--code", "SPX.CBI"],
            ["index", "--code", "QGG01P", "--page", "6"],
            ["sector-news", "--tics-id", "87", "--page", "0"],
            ["sector-etfs", "--tics-id", "-1"],
            ["sector-stocks", "--tics-id", "87", "--code", "A000660"],
            ["news", "--code", "A005930", "--limit", "11"],
            ["news", "--code", "A005930", "--page", "2"],
            ["quote", "--code", "A005930", "--period", "year"],
            ["quote", "--code", "A005930", "--limit", "3"],
            ["quote", "--code", "A005930", "--nation", "kr"],
            ["quote", "--code", "A005930", "--url", "https://elsewhere.test"],
        ]
        with contextlib.redirect_stderr(io.StringIO()), patch.object(pages, "read_page") as read:
            for args in invalid:
                with (
                    self.subTest(args=args),
                    patch.object(sys, "argv", ["script", "--read", "--view", *args]),
                ):
                    with self.assertRaises((ValueError, SystemExit)):
                        pages.main()
        read.assert_not_called()

    def test_location_checks_resolved_path_menu_and_country(self):
        nvidia = plan("filings", "--code", "NVDA")
        resolved = pages.ORIGIN + "/stocks/US19990122001/news"
        path = "/stocks/US19990122001/news"
        self.assertEqual(pages.checked_location(nvidia, resolved, pending_menu=True), path)
        self.assertEqual(pages.checked_location(nvidia, resolved + "?menu=disclosure"), path)
        wrong = [
            (nvidia, resolved),
            (nvidia, resolved + "?menu=news"),
            (nvidia, resolved + "?menu=disclosure&menu=news"),
            (nvidia, resolved + "?menu=disclosure&contentType=news"),
            (nvidia, pages.ORIGIN + "/signin"),
            (nvidia, resolved.replace("/news", "/order")),
            (nvidia, resolved.replace("https:", "http:")),
            (nvidia, resolved.replace(".com/", ".com.example/")),
            (plan("news", "--code", "A005930"), resolved),
            (plan("news", "--code", "US19930122001"), resolved),
            (plan("sector-stocks", "--tics-id", "87"), pages.ORIGIN + "/sector/87?nation=US"),
        ]
        for target, url in wrong:
            with self.subTest(url=url), self.assertRaises(RuntimeError):
                pages.checked_location(target, url)

    def test_overlay_links_only_keep_validated_item_identifiers(self):
        for kind in ("news", "disclosure"):
            path = "/stocks/A005930/news"
            params = {"id": "id:7"}
            if kind == "disclosure":
                params.update(companyCode="005930", reportItem="")
            href = (
                pages.ORIGIN
                + path
                + "?"
                + urlencode(
                    {
                        "contentType": kind,
                        "contentParams": json.dumps({**params, "extra": "discard"}),
                        "unused": "discard",
                    }
                )
            )
            link = pages.item_link(href, path, kind)
            q = parse_qs(urlsplit(link).query)
            self.assertEqual(set(q), {"menu", "contentType", "contentParams"})
            self.assertEqual(json.loads(q["contentParams"][0]), params)
            self.assertNotIn("discard", link)
        path = "/sector/87"
        href = (
            pages.ORIGIN
            + path
            + "?"
            + urlencode(
                {"nation": "US", "contentType": "news", "contentParams": '{"id":"test-id"}'}
            )
        )
        q = parse_qs(urlsplit(pages.item_link(href, path, "news", nation="US")).query)
        self.assertEqual(q["tics-id"], ["87"])
        self.assertNotIn("menu", q)
        with self.assertRaises(RuntimeError):
            pages.item_link(href, path, "news", nation="KR")

    def test_malformed_and_foreign_links_fail_closed(self):
        path = "/stocks/A005930/news"
        url = pages.ORIGIN + path + "?contentType=news&contentParams="
        for href in [
            url.replace("www.", "outside.") + '{"id":"7"}',
            url.replace("A005930", "A000660") + '{"id":"7"}',
            url + '{"id":"7"}&contentType=news',
            url + '{"id":"7"}&contentParams={}',
            url + '{"id":"../invalid"}',
            url + '{"id":7}',
            url + '{"id":"x"}'.replace("x", "a" * 1024),
            url + "[]",
            url + "null",
            url + "{}",
            url + "bad",
        ]:
            with self.subTest(link=href[:100]), self.assertRaises(RuntimeError):
                pages.item_link(href, path, "news")

    def test_index_flow_headers_preserve_all_columns_in_order(self):
        headers = ["일자", "개인", "외국인", "기관계", "기관 상세", "기타법인"]
        group = ["금융투자", "보험", "기타금융", "투신", "사모펀드", "연기금등", "은행"]
        row = [str(i) for i in range(12)]
        table = pages.table_data([headers, group, row])
        self.assertEqual(table["columns"], headers[:4] + group + headers[5:])
        self.assertEqual(table["rows"], [row])
        self.assertEqual(
            pages.table_data([["항목", "2025년", ""], ["매출액", "1억", ""]])["columns"],
            ["항목", "2025년"],
        )
        for invalid in [[], [headers], [headers, group[:-1], row], [headers, group, row[:-1]]]:
            with self.assertRaises(RuntimeError):
                pages.table_data(invalid)

    def test_quote_read_reports_observation_time_and_refuses_unrelated_titles(self):
        obj = plan("quote", "--code", "A005930")
        page = MagicMock()
        page.goto.return_value.status = 200
        page.url = obj["url"]
        page.title.return_value = "12,345원 +1.23% | 예시 종목"
        data = pages.read_browser_view(page, obj)
        self.assertEqual(data["name"], "예시 종목")
        self.assertEqual(data["displayQuote"], "12,345원 +1.23%")
        self.assertEqual(data["productCode"], "A005930")
        self.assertEqual(data["source"], "logged-out-page")
        self.assertTrue(data["readAt"].endswith("+00:00"))
        page.title.return_value = "로그인 | 토스증권"
        with self.assertRaises(RuntimeError):
            pages.read_browser_view(page, obj)

    def test_ticker_requires_a_stable_product_path_after_resolution(self):
        obj = plan("quote", "--code", "NVDA")
        self.assertNotIn("productCode", obj)
        page = MagicMock()
        page.goto.return_value.status = 200
        page.url = pages.ORIGIN + "/stocks/US19990122001/order"
        page.title.return_value = "12,345원 +1.23% | 예시 종목"
        self.assertEqual(pages.read_browser_view(page, obj)["productCode"], "US19990122001")

        def changed_product():
            page.url = pages.ORIGIN + "/stocks/US19930122001/order"
            return "12,345원 +1.23% | 다른 종목"

        page.title.side_effect = changed_product
        with self.assertRaises(RuntimeError):
            pages.read_browser_view(page, obj)

    def test_access_failure_closes_browser_page_and_prevents_result(self):
        obj = plan("quote", "--code", "A005930")
        for status in [403, 429]:
            page = MagicMock()
            page.is_closed.return_value = False

            def navigate(*args, **kwargs):
                response = MagicMock(
                    status=status, url="https://wts-info-api.tossinvest.com/public"
                )
                page.on.call_args.args[1](response)
                return response

            page.goto.side_effect = navigate
            with self.assertRaises(RuntimeError):
                pages.read_browser_view(page, obj)
            page.close.assert_called_once()
            page.goto.assert_called_once()
            page.title.assert_not_called()
