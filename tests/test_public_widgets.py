"""Regression cases for related public widgets, identifiers and continuations."""

import contextlib
import io
import json
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import call, patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import dashboard_ranking
import feed
import filings
import indices
import news
import page_api_check
import sector
import stock_chart
import stock_page
import stock_summary
import tossinvest_api as api

CURSOR = "2026-10-07T09:00:00.123+09:00"


def run(module, *args):
    with (
        patch.object(sys, "argv", [module.__name__, *args]),
        patch.object(api, "emit_output") as emit,
    ):
        module.main()
        emit.assert_called_once()
        text = emit.call_args.args[0]
        return text if "csv" in args else json.loads(text)


class WidgetTests(unittest.TestCase):
    def setUp(self):
        mock = patch.object(api, "get_result")
        self.get = mock.start()
        self.addCleanup(mock.stop)

    def test_cursor_news_uses_items_and_preserves_opaque_continuation(self):
        pointer = "abc+/:=한글"
        self.get.return_value = {
            "items": [{"id": "test:0"}],
            "hasNext": True,
            "nextCursor": pointer,
        }
        args = ["--code", "A005930", "--company-code", "005930", "--pagination", "cursor"]
        result = run(news, *args)
        self.assertIsNone(result["cursor"])
        self.assertEqual(news.rows_from_payload(result), [{"id": "test:0"}])
        self.assertNotIn("page", result)
        self.get.assert_called_once_with(
            "/api/v2/news/companies/005930/cursor?size=20&orderBy=latest"
        )
        self.get.return_value = {"items": [{"id": "test:1"}], "hasNext": False, "nextCursor": None}
        text = run(news, *args, "--cursor", result["news"]["nextCursor"], "--format", "csv")
        url = self.get.call_args.args[0]
        api.validate_request_target(api.BASE_URL, url)
        self.assertEqual(parse_qs(urlsplit(url).query)["cursor"], [pointer])
        self.assertIn("%2B%2F%3A%3D", url)
        self.assertEqual(text.splitlines(), ["id", "test:1"])
        self.assertEqual(self.get.call_count, 2)

    def test_cursor_news_validates_response_and_stops(self):
        bad = [
            None,
            {"body": []},
            {"items": [], "hasNext": 1},
            {"items": [2], "hasNext": False},
            *[
                {"items": [{}], "hasNext": True, "nextCursor": x}
                for x in (None, "", "same", 4, "a\nb", "x" * 513)
            ],
        ]
        for result in bad:
            with self.subTest(result=result):
                self.get.return_value = result
                with self.assertRaises(RuntimeError):
                    news.fetch_news(
                        "005930",
                        20,
                        "test:1",
                        company_code="005930",
                        pagination="cursor",
                        cursor="same",
                    )
        self.assertEqual(self.get.call_count, len(bad))

    def test_incompatible_news_options_fail_before_metadata(self):
        for kwargs in [
            {"cursor": "key"},
            {"pagination": "other"},
            {"key": "\r\n"},
            *[
                dict(pagination="cursor", **other)
                for other in (
                    {"page": 1},
                    {"key": "k"},
                    {"order_by": "relevant"},
                    {"cursor": "\x00"},
                )
            ],
        ]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                news.fetch_news("A005930", 10, None, **kwargs)
        self.get.assert_not_called()

    def test_numbered_contract_and_detail_keep_existing_ids(self):
        self.get.side_effect = [
            {"companyCode": "NAS00208X-E0"},
            {"body": [{"id": "x"}]},
            {"id": "news:x"},
        ]
        obj = news.fetch_news("NVDA", 20, "news:x", page=2, key="key+2", order_by="relevant")
        self.assertEqual(obj["companyCode"], "NAS00208X-E0")
        self.assertEqual(news.rows_from_payload(obj), [{"id": "x"}])
        self.assertEqual(
            self.get.call_args_list[1:],
            [
                call(
                    "/api/v2/news/companies/NAS00208X-E0?size=20&number=2&orderBy=relevant&key=key%2B2"
                ),
                call("/api/v2/news/news:x"),
            ],
        )

    def test_report_only_uses_disclosure_identity_without_list_fetch(self):
        self.get.return_value = {"detail": {}, "fieldMap": {}}
        path = "/api/v1/stock-infos/filings/companies/NAS00208X-E0/report/SEC:8-K:100"
        for item, suffix in (("", ""), ("1.1.2", "?reportItem=1.1.2")):
            self.get.reset_mock()
            obj = run(
                filings,
                "--code",
                "NVDA",
                "--company-code",
                "NAS00208X-E0",
                "--report-id",
                "SEC:8-K:100",
                "--report-item",
                item,
            )
            self.get.assert_called_once_with(path + suffix)
            api.validate_request_target(api.BASE_URL, path + suffix)
            self.assertEqual(obj["detail"], self.get.return_value)
            self.assertNotIn("page", obj)

    def test_malformed_article_and_report_ids_fail_early(self):
        for value in ["", "a\nb", "../x", "a%2Fb", "x?t=1", "a#b", "x" * 161]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    news.fetch_news("NVDA", 20, value)
                with self.assertRaises(ValueError):
                    filings.fetch_report("NVDA", value)
        with self.assertRaises(ValueError):
            filings.fetch_report("NVDA", "test", report_item="../../bad")
        with contextlib.redirect_stderr(io.StringIO()):
            for flags in [("--page", "1"), ("--size", "5"), ("--key", "k"), ("--format", "csv")]:
                with self.assertRaises(SystemExit):
                    run(filings, "--report-id", "test", *flags)
            with self.assertRaises(SystemExit):
                run(filings, "--report-item", "test")
        self.get.assert_not_called()

    def test_new_summary_column_is_sparse_and_uses_a_bounded_batch(self):
        self.get.return_value = {
            "signals": [{"productCode": "A000660", "reasoningDescription": "text"}]
        }
        data = run(
            dashboard_ranking,
            "--kind",
            "ai-signals",
            "--signal-code",
            "005930",
            "--signal-code",
            "A005930",
            "--signal-code",
            "A000660",
        )
        self.assertEqual(data["codes"], ["A005930", "A000660"])
        self.assertEqual(data["result"]["signals"][0]["productCode"], "A000660")
        self.get.assert_called_once_with(
            "/api/v1/dashboard/wts/overview/ai-signals",
            method="POST",
            body={"productCodes": data["codes"]},
        )
        for bad in ([], [".."], ["bad/key"], [f"A{n:06}" for n in range(101)]):
            with self.assertRaises(ValueError):
                dashboard_ranking.fetch_ai_signals(bad)
        self.assertEqual(self.get.call_count, 1)
        for result in ([], {}, {"signals": [{"productCode": "A000660"}]}, {"signals": [1]}):
            self.get.return_value = result
            with self.assertRaises(RuntimeError):
                dashboard_ranking.fetch_ai_signals(["A005930"])

    def test_recommended_feed_rejects_invalid_or_stalled_cursor(self):
        for bad in ("", "bad?key", "x" * 129):
            with self.assertRaises(ValueError):
                feed.fetch_feed("recommended", bad)
        self.get.assert_not_called()
        self.get.return_value = {"feeds": [{"comment": {}}], "key": {"lastRecommendId": "rec:2"}}
        with self.assertRaisesRegex(RuntimeError, "did not advance"):
            feed.fetch_feed("recommended", "rec:2")
        self.assertEqual(self.get.call_count, 1)

    def test_price_header_requires_matching_product_code(self):
        good = {"productCode": "A005930", "close": 12, "closeL": 13}
        wrong = {"productCode": "A000660", "code": "A005930"}
        self.get.side_effect = [{}, {"prices": [wrong, good]}]
        obj = run(stock_summary, "--price-version", "v4", "--no-overview")
        self.assertEqual(obj["price"], good)
        self.assertEqual(
            self.get.call_args_list[-1],
            call("/api/v4/stock-prices/detail?productCodes=A005930&localizedCurrency=KRW"),
        )
        self.get.side_effect = [{"code": "US19990122001"}, {"prices": [wrong]}]
        obj = run(
            stock_page, "--code", "NVDA", "--no-ai-detail", "--no-comments", "--price-version", "v4"
        )
        self.assertIsNone(obj["price"])
        self.assertIn("US19990122001", self.get.call_args.args[0])
        self.get.side_effect = [[{"code": "A005930"}]]
        self.assertTrue(api.fetch_price_rows("005930", "v3"))
        self.assertEqual(
            self.get.call_args, call("/api/v3/stock-prices/details?productCodes=A005930")
        )

    def test_price_shape_drift_never_requests_another_version(self):
        for malformed in [
            [],
            None,
            {},
            {"prices": {}},
            {"prices": [None]},
            {"prices": [{"code": "A005930"}]},
        ]:
            self.get.return_value = malformed
            self.get.reset_mock()
            with self.assertRaises(RuntimeError):
                api.fetch_price_rows("005930", "v4")
            self.assertEqual(self.get.call_count, 1)

    def test_chart_preset_and_datetime_round_trip(self):
        self.get.return_value = {"candles": []}
        for market, product, interval in [
            ("us-s", "US19990122001", "week:1"),
            ("us-s", "US19990122001", "month:1"),
            ("kr-s", "A005930", "min:1"),
        ]:
            obj = run(
                stock_chart,
                "--web-chart",
                "--code",
                product,
                "--securities-type",
                market,
                "--range",
                interval,
                "--count",
                "90",
                "--from",
                CURSOR,
            )
            self.assertEqual(obj["path"], self.get.call_args.args[0])
            url = urlsplit(obj["path"])
            self.assertEqual(url.path, f"/api/v1/c-chart/{market}/{product}/{interval}")
            self.assertEqual(
                parse_qs(url.query),
                {"useAdjustedRate": ["true"], "count": ["90"], "from": [CURSOR]},
            )
            self.assertIn("%2B09%3A00", url.query)
        obj = run(stock_chart, "--invest-mode", "integrated", "--count", "100")
        self.assertEqual(
            obj["path"],
            "/api/v1/c-chart/kr-s/A005930/day:1?count=100&investMode=integrated&useAdjustedRate=true",
        )

    def test_bad_chart_window_stops_before_lookup(self):
        for args in [
            ["--securities-type", "us-s", "--invest-mode", "integrated"],
            ["--range", "week:1", "--invest-mode", "integrated"],
            ["--from", "2026-01-01"],
            ["--from", "not a timestamp"],
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                run(stock_chart, *args)
        with contextlib.redirect_stderr(io.StringIO()):
            for args in [
                ["--web-chart", "--session", "all"],
                ["--web-chart", "--invest-mode", "krx"],
            ]:
                with self.assertRaises(SystemExit):
                    run(stock_chart, *args)
        self.get.assert_not_called()

    def test_single_index_widgets_skip_initial_info_and_price(self):
        self.get.return_value = {"series": []}
        for widget, args, expected, field in [
            (
                "net-buying-daily",
                ["--net-buying-from", "2026-10-13"],
                "/api/v1/stock-infos/index/net-buying/daily?code=KGG01P&count=35&from=2026-10-13",
                "netBuying",
            ),
            (
                "net-buying-range",
                [
                    "--net-buying-from",
                    "2026-10-13",
                    "--net-buying-range",
                    "month",
                    "--net-buying-count",
                    "5",
                ],
                "/api/v1/stock-infos/index/net-buying/range?code=KGG01P&range=month&from=2026-10-13&count=5",
                "netBuying",
            ),
            (
                "daily-quotes",
                ["--daily-quote-count", "35", "--daily-quote-from", CURSOR],
                "/api/v1/c-chart/kr-s/KGG01P/day:1?count=35&from=2026-10-07T09%3A00%3A00.123%2B09%3A00&useAdjustedRate=true",
                "dailyQuotes",
            ),
            (
                "fx-chart",
                ["--fx-range", "3m", "--fx-step", "day:1"],
                "/api/v1/r-chart/fx/EXCHANGE_RATE/3m/day:1?last=false&useAdjustedRate=true&currency=USD",
                "fxChart",
            ),
        ]:
            with self.subTest(widget=widget):
                self.get.reset_mock()
                obj = run(indices, "--only", widget, *args)
                self.get.assert_called_once_with(expected)
                self.assertIn(field, obj)
                self.assertNotIn("info", obj)
                self.assertNotIn("price", obj)
                if widget == "fx-chart":
                    self.assertEqual(obj["code"], "EXCHANGE_RATE")
                if field == "netBuying":
                    self.assertEqual(list(obj[field]), [widget.rsplit("-", 1)[1]])

    def test_bad_widget_dates_and_mixed_flags_do_not_query(self):
        for args in [
            ["--only", "fx-chart", "--include-chart"],
            ["--daily-quote-from", CURSOR],
            ["--only", "daily-quotes", "--daily-quote-from", "2026-01-01"],
            ["--only", "net-buying-daily", "--net-buying-from", CURSOR],
            ["--include-net-buying", "--net-buying-from", "2026-02-30"],
            ["--only", "net-buying-range", "--net-buying-count", "0"],
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                run(indices, *args)
        self.get.assert_not_called()

    def test_net_buying_from_requires_a_net_buying_table(self):
        self.get.return_value = {}
        obj = run(indices, "--include-net-buying")
        today = date.today().isoformat()
        paths = [call.args[0] for call in self.get.call_args_list]
        self.assertIn(
            f"/api/v1/stock-infos/index/net-buying/daily?code=KGG01P&count=35&from={today}",
            paths,
        )
        self.assertIn(
            f"/api/v1/stock-infos/index/net-buying/range?code=KGG01P&range=week&from={today}&count=35",
            paths,
        )
        calls_after_default = self.get.call_count
        for args in (
            ["--net-buying-from", "2026-10-13"],
            ["--only", "fx-chart", "--net-buying-from", "2026-10-13"],
            ["--only", "daily-quotes", "--net-buying-from", "2026-10-13"],
            ["--only", "net-buying-daily", "--net-buying-from", ""],
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                run(indices, *args)
        self.assertEqual(self.get.call_count, calls_after_default)
        self.assertEqual(set(obj["netBuying"]), {"range", "daily"})

    def test_underfull_sector_page_keeps_server_next_page(self):
        self.get.side_effect = [
            {},
            {},
            {"stocks": [{}] * 10},
            {"etfs": []},
            {"body": [{}] * 3, "lastPage": False, "pagingParam": {"number": 3, "size": 5}},
        ]
        p = run(sector, "--tics-id", "87", "--nation", "us", "--news-page", "2")
        paging = p["_meta"]["pagination"]
        self.assertEqual(paging["news"]["page"], 2)
        self.assertEqual(paging["news"]["pageSize"], 5)
        self.assertEqual(paging["news"]["returnedRows"], 3)
        self.assertEqual(paging["stocks"]["returnedRows"], 10)
        self.assertEqual(paging["etfs"]["returnedRows"], 0)
        self.assertEqual(p["news"]["pagingParam"]["number"], 3)
        self.assertFalse(p["news"]["lastPage"])
        self.assertEqual(p["request"]["stocks"]["nation"], "US")
        self.assertEqual(p["request"]["etfs"]["nation"], "ALL")
        self.assertEqual(self.get.call_count, 5)

    def test_offline_page_plan_has_no_guessed_company_or_live_reads(self):
        with patch.object(api, "request_json") as request:
            data = run(
                page_api_check, "--pages", "news,order,news", "--web-variants", "--plan-only"
            )
            self.assertTrue(data["planOnly"])
            self.assertIsNone(data["companyCode"])
            self.assertEqual(data["pages"], ["news", "order"])
            paths = [item["path"] for item in data["checks"]]
            self.assertEqual(
                paths[:3],
                [
                    "/api/v2/news/companies/{companyCode}/cursor?size=5&orderBy=latest",
                    "/api/v2/news/companies/{companyCode}?size=5&orderBy=relevant",
                    "/api/v1/stock-detail/companies/{companyCode}/filings?number=1&size=5",
                ],
            )
            self.assertIn(
                "/api/v4/stock-prices/detail?productCodes=A005930&localizedCurrency=KRW", paths
            )
            self.assertIn("/api/v1/c-chart/kr-s/A005930/day:1?count=5&useAdjustedRate=true", paths)
            self.assertNotIn("UNRESOLVED", json.dumps(run(page_api_check, "--plan-only")))
            self.assertFalse(any("ok" in item for item in data["checks"]))
            self.get.assert_not_called()
            request.assert_not_called()

    def test_etf_plan_uses_known_company_for_both_tabs_without_metadata_read(self):
        with patch.object(api, "request_json") as request:
            data = run(
                page_api_check,
                "--code",
                "A0162Z0",
                "--pages",
                "analytics,news",
                "--plan-only",
                "--web-variants",
                "--company-code",
                "EFKSP0162Z0",
            )
            paths = [item["path"] for item in data["checks"]]
            self.assertEqual(data["companyCode"], "EFKSP0162Z0")
            self.assertIn("/api/v2/companies/EFKSP0162Z0/tics", paths)
            self.assertIn("/api/v2/stock-infos/A0162Z0/overview", paths)
            self.assertIn("/api/v2/news/companies/EFKSP0162Z0/cursor?size=5&orderBy=latest", paths)
            self.assertIn(
                "/api/v1/stock-detail/companies/EFKSP0162Z0/filings?number=1&size=5", paths
            )
            self.assertNotIn("{companyCode}", str(paths))
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                run(page_api_check, "--pages", "news", "--company-code", "EFKSP0162Z0")
            with self.assertRaises(ValueError):
                run(page_api_check, "--plan-only", "--company-code", "../x")
            self.get.assert_not_called()
            request.assert_not_called()

    def test_unresolved_plan_cannot_run_even_its_first_check(self):
        plan = page_api_check.build_check_plan(
            "A069500",
            ["order", "news"],
            start="",
            end="",
            news_size=5,
            filing_size=5,
            tick_count=5,
            candle_count=5,
        )
        self.assertIn("/companies/{companyCode}/filings", plan[-1].path)
        with patch.object(api, "request_json") as request:
            with self.assertRaisesRegex(ValueError, "companyCode"):
                page_api_check.run_checks(plan)
            request.assert_not_called()

    def test_web_check_metadata_and_failure_boundary(self):
        self.get.return_value = {"companyCode": "observed-id"}
        with patch.object(api, "request_json", side_effect=RuntimeError("stop")) as request:
            with self.assertRaisesRegex(RuntimeError, "stop"):
                run(page_api_check, "--web-variants", "--pages", "news")
            self.get.assert_called_once()
            request.assert_called_once_with(
                "/api/v2/news/companies/observed-id/cursor?size=5&orderBy=latest",
                method="GET",
                body=None,
            )

    def test_page_check_rejects_empty_and_reversed_window_before_reads(self):
        with patch.object(api, "request_json") as request:
            for args in [["--pages", ","], ["--from", "2026-03-20", "--to", "2026-03-19"]]:
                with self.assertRaises(ValueError):
                    run(page_api_check, *args)
            self.get.assert_not_called()
            request.assert_not_called()

    def test_chart_page_uses_only_public_candle_fields_and_correct_times(self):
        row = {
            "dt": CURSOR,
            "base": 5,
            "open": 7,
            "high": 12,
            "low": 4,
            "close": 9.5,
            "volume": 120,
            "amount": 1240,
            "extra": {"omit": True},
        }
        older = {**row, "dt": "2026-10-06T09:00:00+09:00"}
        data = {
            "code": "A005930",
            "candles": [row, older],
            "unused": "drop",
            "nextDateTime": "ignore",
        }
        output = stock_chart.displayed_candles(data, "A005930", 1)
        self.assertEqual(list(output), ["code", "candles"])
        self.assertEqual(output["candles"], [{k: v for k, v in row.items() if k != "extra"}])
        for rows in (
            [],
            [None],
            [row, row],
            [older, row],
            [{**row, "dt": "2026-10-07"}],
            [{**row, "dt": "invalid"}],
            [{**row, "close": True}],
            [{**row, "volume": float("inf")}],
        ):
            with self.subTest(rows=rows), self.assertRaises((RuntimeError, ValueError)):
                stock_chart.displayed_candles({**data, "candles": rows}, "A005930", 2)
        with self.assertRaisesRegex(RuntimeError, "product"):
            stock_chart.displayed_candles(data, "A000660", 2)
        self.get.assert_not_called()

    def test_chart_page_supports_calculations_and_never_replays_requests(self):
        candles = [{"dt": f"2026-10-0{n}T09:00:00+09:00", "close": n} for n in (4, 3, 2, 1)]
        data = {"chart": {"candles": candles}, "source": "logged-out-page-chart", "code": "A005930"}
        with patch.object(stock_chart, "read_page_chart", return_value=data) as read:
            result = run(
                stock_chart, "--read-page", "--range", "week:1", "--count", "4", "--sma-period", "2"
            )
            read.assert_called_once_with("A005930", "kr-s", "week:1", 4)
            self.assertEqual(result["chart"]["candles"][0]["sma2"], 3.5)
        with patch.object(stock_chart, "read_page_chart", side_effect=RuntimeError("stop")):
            with self.assertRaises(RuntimeError):
                run(stock_chart, "--read-page")
        self.get.assert_not_called()

    def test_chart_page_rejects_guessed_symbols_and_mixed_options_preflight(self):
        with patch("public_page.fresh_page") as browser, contextlib.redirect_stderr(io.StringIO()):
            for args in [
                ["--code", "NVDA", "--securities-type", "us-s"],
                ["--code", "A005930", "--securities-type", "us-s"],
                ["--code", "A005930/../invalid"],
                ["--web-chart"],
                ["--session", "all"],
                ["--from", CURSOR],
                ["--no-adjusted-rate"],
                ["--currency", "USD"],
                ["--count", "301"],
                ["--range", "week:1", "--count", "451"],
            ]:
                with self.subTest(args=args), self.assertRaises((ValueError, SystemExit)):
                    run(stock_chart, "--read-page", *args)
            browser.assert_not_called()
        self.get.assert_not_called()
