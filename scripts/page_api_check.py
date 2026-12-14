#!/usr/bin/env python3
"""Smoke-check read-only TossInvest APIs used by selected stock pages."""

from __future__ import annotations

import argparse
import re
from dataclasses import asdict, dataclass, replace
from datetime import date
from typing import Any

import filings
import news
import stock_chart
import tossinvest_api as api
import trading_trend

DEFAULT_PAGES = ("order", "analytics", "news", "transaction-status")
MAX_SUMMARY_KEYS = 24
MAX_SUMMARY_ROW_KEYS = 18
ROW_KEYS = (
    "body",
    "candles",
    "prices",
    "compositions",
    "majorList",
    "minorList",
    "items",
    "graph",
    "table",
    "tables",
    "graphs",
    "top5ActivityList",
    "indicatorSections",
    "analystReportGroups",
)
_KR_PRODUCT_CODE_RE = re.compile(r"A[0-9][0-9A-Z]{5}")
_COMPANY_PLACEHOLDER = "{companyCode}"


@dataclass(frozen=True)
class EndpointCheck:
    page: str
    purpose: str
    method: str
    path: str
    body: dict[str, Any] | None = None


@dataclass(frozen=True)
class CheckContext:
    product_code: str
    company_code: str
    start: str
    end: str
    news_size: int
    filing_size: int
    tick_count: int
    candle_count: int
    web_variants: bool = False


def build_check_plan(
    code: str,
    pages: list[str],
    *,
    start: str,
    end: str,
    news_size: int,
    filing_size: int,
    tick_count: int,
    candle_count: int,
    company_code: str | None = None,
    web_variants: bool = False,
) -> list[EndpointCheck]:
    product_code = api.normalize_product_code(code)
    if not _KR_PRODUCT_CODE_RE.fullmatch(product_code):
        raise ValueError("page API smoke checks require a KR product code such as A005930")
    if not pages:
        raise ValueError("select at least one page")
    if "transaction-status" in pages:
        if any(date.fromisoformat(s).isoformat() != s for s in (start, end)) or start > end:
            raise ValueError("use valid YYYY-MM-DD dates with --from no later than --to")
    # Use a valid temporary segment for the shared path builders. Never infer a
    # company from a KR product code, even when the product is all digits.
    temporary = "UNRESOLVED_COMPANY_CODE"
    context = CheckContext(
        product_code=product_code,
        company_code=api.company_code_path_segment(
            company_code if company_code is not None else temporary
        ),
        start=start,
        end=end,
        news_size=news_size,
        filing_size=filing_size,
        tick_count=tick_count,
        candle_count=candle_count,
        web_variants=web_variants,
    )
    page_builders = {
        "order": _order_checks,
        "analytics": _analytics_checks,
        "news": _news_checks,
        "transaction-status": _transaction_status_checks,
    }
    plan: list[EndpointCheck] = []
    for page in dict.fromkeys(pages):
        if page not in page_builders:
            raise ValueError(f"unknown page: {page}")
        plan.extend(page_builders[page](context))
    if company_code is None:
        return [
            replace(item, path=item.path.replace(temporary, _COMPANY_PLACEHOLDER)) for item in plan
        ]
    return plan


def _order_checks(context: CheckContext) -> list[EndpointCheck]:
    return [
        EndpointCheck(
            "order",
            "common stock detail UI",
            "GET",
            f"/api/v1/stock-detail/ui/{context.product_code}/common",
        ),
        EndpointCheck(
            "order",
            "stock header info",
            "GET",
            f"/api/v1/stock-infos/header/{context.product_code}",
        ),
        EndpointCheck(
            "order",
            "WTS badges",
            "GET",
            f"/api/v1/stock-infos/{context.product_code}/wts-badges",
        ),
        EndpointCheck(
            "order", "stock metadata", "GET", f"/api/v2/stock-infos/{context.product_code}"
        ),
        EndpointCheck(
            "order",
            "price details",
            "GET",
            api.price_details_path(context.product_code, "v4" if context.web_variants else "v3"),
        ),
        EndpointCheck(
            "order",
            "quote book",
            "GET",
            api.build_path(
                f"/api/v3/stock-prices/{context.product_code}/quotes", {"investMode": "krx"}
            ),
        ),
        EndpointCheck(
            "order",
            "intraday ticks",
            "GET",
            api.build_path(
                f"/api/v2/stock-prices/{context.product_code}/ticks",
                {"viewType": "krx", "count": context.tick_count, "investMode": "krx"},
            ),
        ),
        EndpointCheck(
            "order",
            "upper/lower bounds",
            "GET",
            f"/api/v2/stock-prices/{context.product_code}/upper-lower",
        ),
        EndpointCheck(
            "order",
            "daily c-chart candles",
            "GET",
            stock_chart.build_chart_path(
                context.product_code,
                "kr-s",
                "day:1",
                context.candle_count,
                None if context.web_variants else "all",
                None if context.web_variants else "krx",
                True,
            ),
        ),
    ]


def _analytics_checks(context: CheckContext) -> list[EndpointCheck]:
    post_paths = [
        (
            "comprehensive financial statements",
            f"/api/v2/companies/{context.product_code}/financial-statements/comprehensive",
        ),
        (
            "financial statement records",
            f"/api/v2/companies/{context.product_code}/financial-statement-records",
        ),
        (
            "revenue estimate",
            f"/api/v2/companies/{context.product_code}/financial/estimate/revenue",
        ),
        ("EPS estimate", f"/api/v2/companies/{context.product_code}/financial/estimate/eps"),
        (
            "operating income estimate",
            f"/api/v2/companies/{context.product_code}/financial/estimate/operating-income",
        ),
        ("valuation", f"/api/v2/stock-infos/evaluation/{context.product_code}"),
        (
            "valuation comparison",
            f"/api/v2/stock-infos/evaluation-comparison/{context.product_code}",
        ),
        ("stability", f"/api/v2/stock-infos/stability/{context.product_code}"),
        (
            "revenue and net profit",
            f"/api/v2/stock-infos/revenue-and-net-profit/{context.product_code}",
        ),
        ("operating income", f"/api/v2/stock-infos/operating-income/{context.product_code}"),
    ]
    checks = [
        EndpointCheck(
            "analytics",
            "sales composition",
            "GET",
            f"/api/v1/companies/{context.company_code}/sales-compositions",
        ),
        EndpointCheck(
            "analytics", "related themes", "GET", f"/api/v2/companies/{context.company_code}/tics"
        ),
        EndpointCheck(
            "analytics",
            "stock overview",
            "GET",
            f"/api/v2/stock-infos/{context.product_code}/overview",
        ),
        EndpointCheck(
            "analytics",
            "business/holding composition",
            "GET",
            f"/api/v2/stock-infos/{context.product_code}/compositions",
        ),
        EndpointCheck(
            "analytics",
            "consensus",
            "GET",
            f"/api/v2/stock-infos/consensus/{context.product_code}",
        ),
        EndpointCheck(
            "analytics",
            "analyst opinion",
            "GET",
            f"/api/v1/stock-detail/ui/wts/{context.product_code}/analyst-opinion",
        ),
        EndpointCheck(
            "analytics",
            "analyst reports",
            "GET",
            f"/api/v1/stock-detail/ui/wts/{context.product_code}/analyst-reports",
        ),
        EndpointCheck(
            "analytics",
            "investment indicators",
            "GET",
            f"/api/v1/stock-detail/ui/wts/{context.product_code}/investment-indicators",
        ),
        EndpointCheck(
            "analytics",
            "analytics section order",
            "GET",
            f"/api/v1/stock-detail/ui/wts/{context.product_code}/section-orders",
        ),
        EndpointCheck(
            "analytics",
            "dividend summary",
            "GET",
            f"/api/v1/stock-infos/dividend/{context.product_code}/summary",
        ),
        EndpointCheck(
            "analytics",
            "dividend years",
            "GET",
            f"/api/v1/stock-infos/dividend/{context.product_code}/years",
        ),
        EndpointCheck(
            "analytics",
            "dividend yield histories",
            "GET",
            f"/api/v1/stock-infos/{context.product_code}/dividends/yield-ratio/histories",
        ),
        EndpointCheck(
            "analytics",
            "financial estimate date",
            "GET",
            f"/api/v2/companies/{context.product_code}/financial/estimate/date",
        ),
    ]
    checks.extend(
        EndpointCheck("analytics", purpose, "POST", path, {}) for purpose, path in post_paths
    )
    return checks


def _news_checks(context: CheckContext) -> list[EndpointCheck]:
    company = context.company_code
    if context.web_variants:
        checks = [
            EndpointCheck(
                "news",
                "latest company news",
                "GET",
                news.build_latest_news_path(company, context.news_size),
            ),
            EndpointCheck(
                "news",
                "relevant company news",
                "GET",
                news.build_company_news_path(company, context.news_size, order_by="relevant"),
            ),
        ]
    else:
        checks = [
            EndpointCheck(
                "news",
                "company news",
                "GET",
                news.build_company_news_path(company, context.news_size),
            )
        ]
    checks.append(
        EndpointCheck(
            "news",
            "company filings",
            "GET",
            filings.build_filings_path(company, 1, context.filing_size, None),
        )
    )
    return checks


def _transaction_status_checks(context: CheckContext) -> list[EndpointCheck]:
    checks = [
        EndpointCheck(
            "transaction-status",
            "broker trading ranking",
            "GET",
            api.build_path("/api/v1/mds/broker/trading-ranking", {"code": context.product_code}),
        ),
        EndpointCheck(
            "transaction-status",
            "investor trading trend",
            "GET",
            api.build_path(
                "/api/v1/stock-infos/trade/trend/trading-trend",
                {"productCode": context.product_code, "size": 5},
            ),
        ),
        EndpointCheck(
            "transaction-status",
            "program trading",
            "GET",
            api.build_path(
                "/api/v1/stock-infos/trade/trend/program-trading",
                {"productCode": context.product_code, "size": 5},
            ),
        ),
        EndpointCheck(
            "transaction-status",
            "fixed-date trading trend",
            "GET",
            api.build_path(
                "/api/v1/stock-infos/trade/trend/fixed-trading-trend",
                {"productCode": context.product_code, "from": context.start, "to": context.end},
            ),
        ),
        EndpointCheck(
            "transaction-status",
            "accumulated fixed trading trend",
            "GET",
            api.build_path(
                "/api/v1/stock-infos/trade/trend/accumulated-fixed-trading-trend",
                {"productCode": context.product_code, "from": context.start, "to": context.end},
            ),
        ),
        EndpointCheck(
            "transaction-status",
            "accumulated fixed trend detail",
            "GET",
            api.build_path(
                "/api/v1/stock-infos/trade/trend/accumulated-fixed-trading-trend/detail",
                {"productCode": context.product_code, "from": context.start, "to": context.end},
            ),
        ),
    ]
    checks.extend(
        EndpointCheck(
            "transaction-status",
            {
                "credit": "legacy combined credit info",
                "margin-loan": "credit financing",
                "securities-landing": "credit stock lending",
            }.get(mds_type, mds_type.replace("-", " ")),
            "GET",
            trading_trend.build_mds_info_path(context.product_code, mds_type, 5),
        )
        for mds_type in trading_trend.MDS_INFO_TYPES
    )
    return checks


def summarize_result(result: Any) -> dict[str, Any]:
    if isinstance(result, dict):
        summary: dict[str, Any] = {
            "type": "object",
            "keys": list(result.keys())[:MAX_SUMMARY_KEYS],
        }
        for key in ROW_KEYS:
            rows = result.get(key)
            if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                summary["rowKeys"] = {key: list(rows[0].keys())[:MAX_SUMMARY_ROW_KEYS]}
                break
        return summary
    if isinstance(result, list):
        summary = {"type": "list", "len": len(result)}
        if result and isinstance(result[0], dict):
            summary["itemKeys"] = list(result[0].keys())[:MAX_SUMMARY_KEYS]
        return summary
    return {"type": type(result).__name__}


def run_checks(plan: list[EndpointCheck]) -> list[dict[str, Any]]:
    if any(_COMPANY_PLACEHOLDER in item.path for item in plan):
        raise ValueError("Resolve companyCode from metadata before running checks")
    rows: list[dict[str, Any]] = []
    for item in plan:
        payload = api.request_json(item.path, method=item.method, body=item.body)
        result = api.result_or_raise(payload)
        rows.append(
            {
                "page": item.page,
                "purpose": item.purpose,
                "method": item.method,
                "path": item.path,
                "ok": True,
                "resultShape": summarize_result(result),
            }
        )
    return rows


def _parse_pages(value: str) -> list[str]:
    if value.strip().lower() == "all":
        return list(DEFAULT_PAGES)
    return list(dict.fromkeys(page.strip() for page in value.split(",") if page.strip()))


def main() -> int:
    parser = argparse.ArgumentParser(
        description=("Fail-fast smoke check for read-only TossInvest KR stock page API groups.")
    )
    parser.add_argument(
        "--code",
        default="A005930",
        help="KR TossInvest product code (community uses community_comments.py)",
    )
    parser.add_argument(
        "--pages",
        default="all",
        help="Comma-separated pages: order,analytics,news,transaction-status; or all",
    )
    parser.add_argument("--from", dest="start", default="2026-04-01", help="Start date YYYY-MM-DD")
    parser.add_argument("--to", dest="end", default="2026-04-24", help="End date YYYY-MM-DD")
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="Describe checks offline. Unknown company identifiers remain placeholders.",
    )
    parser.add_argument(
        "--company-code",
        help="Use a previously observed company ID in an offline news or analytics plan",
    )
    parser.add_argument(
        "--web-variants",
        action="store_true",
        help="Use the v4 header, main daily candle options and two observed news variants",
    )
    parser.add_argument("--news-size", type=int, default=5)
    parser.add_argument("--filing-size", type=int, default=5)
    parser.add_argument("--ticks", type=int, default=5)
    parser.add_argument("--candles", type=int, default=5)
    api.add_json_format_argument(parser)
    parser.add_argument("--output", help="Write JSON output to a file")
    args = parser.parse_args()

    pages = _parse_pages(args.pages)
    needs_company = bool({"news", "analytics"}.intersection(pages))
    if args.company_code is not None and not (args.plan_only and needs_company):
        parser.error("--company-code requires --plan-only and a news or analytics page")
    options = {
        "web_variants": args.web_variants,
        "start": args.start,
        "end": args.end,
        "news_size": api.require_int_range("news-size", args.news_size, minimum=1, maximum=50),
        "filing_size": api.require_int_range(
            "filing-size", args.filing_size, minimum=1, maximum=50
        ),
        "tick_count": api.require_int_range("ticks", args.ticks, minimum=1, maximum=100),
        "candle_count": api.require_int_range("candles", args.candles, minimum=1, maximum=200),
    }
    # Validate the requested scope and bounds before the optional metadata read.
    company_code = (
        api.validate_company_code(args.company_code) if args.company_code is not None else None
    )
    plan = build_check_plan(args.code, pages, company_code=company_code, **options)
    if args.plan_only:
        checks = [asdict(item) for item in plan]
    else:
        if needs_company:
            company_code = api.resolve_company_code(args.code)
            plan = build_check_plan(args.code, pages, company_code=company_code, **options)
        checks = run_checks(plan)
    payload = {
        "code": api.normalize_product_code(args.code),
        "pages": pages,
        "companyCode": company_code,
        "checks": checks,
    }
    if args.plan_only:
        payload["planOnly"] = True
    api.emit_output(api.render_json(payload), args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(api.run_cli(main))
