#!/usr/bin/env python3
"""Fetch read-only TossInvest company filing lists."""

from __future__ import annotations

import argparse
from typing import Any

import tossinvest_api as api


def build_filings_path(code: str, page: int, size: int, key: str | None) -> str:
    return api.build_path(
        f"/api/v1/stock-detail/companies/{api.company_code_path_segment(code)}/filings",
        {"number": page, "size": size, "key": api.paging_value("key", key)},
    )


def fetch_report(
    code: str, report_id: str, *, company_code: str | None = None, report_item: str | None = None
) -> dict[str, Any]:
    report = api.public_item_id("report-id", report_id)
    item = None if report_item in (None, "") else api.public_item_id("report-item", report_item)
    company = api.resolve_company_code(code, company_code=company_code)
    path = api.build_path(
        f"/api/v1/stock-infos/filings/companies/{api.company_code_path_segment(company)}/report/{report}",
        {"reportItem": item},
    )
    return {
        "code": api.normalize_product_code(code),
        "companyCode": company,
        "reportId": report,
        "reportItem": item,
        "detail": api.get_result(path),
    }


def fetch_filings(
    code: str,
    page: int,
    size: int,
    key: str | None,
    *,
    company_code: str | None = None,
) -> dict[str, Any]:
    page = api.require_int_range("page", page, minimum=1, maximum=1000)
    size = api.require_int_range("size", size, minimum=1, maximum=100)
    key = api.paging_value("key", key)
    resolved_company_code = api.resolve_company_code(code, company_code=company_code)
    result = api.get_result(build_filings_path(resolved_company_code, page, size, key))
    return {
        "code": api.normalize_product_code(code),
        "companyCode": resolved_company_code,
        "page": page,
        "size": size,
        "key": key,
        "result": result,
    }


def rows_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    result = payload.get("result")
    body = result.get("body") if isinstance(result, dict) else None
    if not isinstance(body, list):
        raise RuntimeError("Unexpected filings response shape")
    return body


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch TossInvest filing list for a stock/company code."
    )
    parser.add_argument("--code", default="A005930", help="TossInvest product code")
    parser.add_argument(
        "--company-code",
        help="Use an already observed company ID for --code without metadata lookup",
    )
    parser.add_argument("--page", type=int, help="Page number (default 1)")
    parser.add_argument("--size", type=int, help="Rows per page (default 20)")
    parser.add_argument("--key", help="Paging key from a previous response")
    parser.add_argument("--report-id", help="Fetch one linked disclosure instead of the list")
    parser.add_argument("--report-item", help="Optional reportItem from that disclosure")
    parser.add_argument("--format", choices=["json", "csv"], default="json")
    parser.add_argument("--output", help="Write output to a file")
    args = parser.parse_args()

    if args.report_id is not None:
        if args.format == "csv" or any(v is not None for v in (args.key, args.page, args.size)):
            parser.error("--report-id requires JSON and excludes --page, --size and --key")
        payload = fetch_report(
            args.code, args.report_id, company_code=args.company_code, report_item=args.report_item
        )
    else:
        if args.report_item is not None:
            parser.error("--report-item requires --report-id")
        payload = fetch_filings(
            args.code,
            args.page if args.page is not None else 1,
            args.size if args.size is not None else 20,
            args.key,
            company_code=args.company_code,
        )
    if args.format == "csv":
        text = api.render_csv(rows_from_payload(payload))
    else:
        text = api.render_json(payload)
    api.emit_output(text, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(api.run_cli(main))
