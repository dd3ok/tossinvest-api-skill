#!/usr/bin/env python3
"""Fetch read-only TossInvest company news."""

from __future__ import annotations

import argparse
from typing import Any

import tossinvest_api as api

ORDER_BY_VALUES = {"latest", "relevant"}


def build_company_news_path(
    code: str,
    size: int,
    page: int = 1,
    order_by: str | None = None,
    key: str | None = None,
) -> str:
    page = api.require_int_range("page", page, minimum=1, maximum=1000)
    normalized_order_by = validate_order_by(order_by)
    return api.build_path(
        f"/api/v2/news/companies/{api.company_code_path_segment(code)}",
        {
            "size": size,
            "number": page if page > 1 else None,
            "orderBy": normalized_order_by,
            "key": validate_paging_key(key),
        },
    )


def validate_paging_key(key: str | None) -> str | None:
    return api.paging_value("key", key)


def build_latest_news_path(company_code: str, size: int, cursor: str | None = None) -> str:
    return api.build_path(
        f"/api/v2/news/companies/{api.company_code_path_segment(company_code)}/cursor",
        {
            "size": api.require_int_range("size", size, minimum=1, maximum=100),
            "orderBy": "latest",
            "cursor": api.paging_value("cursor", cursor),
        },
    )


def validate_cursor_page(result: Any, cursor: str | None) -> None:
    if (
        not isinstance(result, dict)
        or not isinstance(result.get("items"), list)
        or not all(isinstance(row, dict) for row in result["items"])
        or not isinstance(result.get("hasNext"), bool)
    ):
        raise RuntimeError("Unexpected latest news response shape")
    if result["hasNext"]:
        try:
            next_cursor = api.paging_value("nextCursor", result.get("nextCursor"))
        except ValueError:
            raise RuntimeError("Invalid latest news nextCursor") from None
        if next_cursor is None or next_cursor == cursor:
            raise RuntimeError("Missing or non-advancing latest news nextCursor")


def validate_order_by(order_by: str | None) -> str | None:
    if order_by is None:
        return None
    normalized = order_by.strip().lower()
    if normalized not in ORDER_BY_VALUES:
        expected = ", ".join(sorted(ORDER_BY_VALUES))
        raise ValueError(f"order-by must be one of: {expected}")
    return normalized


def build_news_detail_path(news_id: str) -> str:
    return f"/api/v2/news/{api.public_item_id('news-id', news_id)}"


def fetch_news(
    code: str,
    size: int,
    news_id: str | None,
    *,
    page: int | None = None,
    order_by: str | None = None,
    key: str | None = None,
    company_code: str | None = None,
    pagination: str = "numbered",
    cursor: str | None = None,
) -> dict[str, Any]:
    size = api.require_int_range("size", size, minimum=1, maximum=100)
    order_by = validate_order_by(order_by)
    detail_path = build_news_detail_path(news_id) if news_id is not None else None
    if pagination == "cursor":
        if page is not None or key is not None or order_by == "relevant":
            raise ValueError("cursor pagination is latest only and excludes --page and --key")
        cursor = api.paging_value("cursor", cursor)
        order_by = "latest"
    elif pagination == "numbered":
        if cursor is not None:
            raise ValueError("--cursor requires --pagination cursor")
        page = api.require_int_range("page", 1 if page is None else page, minimum=1, maximum=1000)
        key = validate_paging_key(key)
    else:
        raise ValueError("pagination must be numbered or cursor")
    resolved_company_code = api.resolve_company_code(code, company_code=company_code)
    payload: dict[str, Any] = {
        "code": api.normalize_product_code(code),
        "companyCode": resolved_company_code,
        "size": size,
        "orderBy": order_by,
    }
    if pagination == "cursor":
        result = api.get_result(build_latest_news_path(resolved_company_code, size, cursor))
        validate_cursor_page(result, cursor)
        payload.update(pagination=pagination, cursor=cursor, news=result)
    else:
        path = build_company_news_path(resolved_company_code, size, page, order_by, key)
        payload.update(page=page, key=key, news=api.get_result(path))
    if detail_path is not None:
        payload["detail"] = api.get_result(detail_path)
    return payload


def rows_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    news = payload.get("news")
    field = "items" if payload.get("pagination") == "cursor" else "body"
    body = news.get(field) if isinstance(news, dict) else None
    if not isinstance(body, list) or not all(isinstance(row, dict) for row in body):
        raise RuntimeError("Unexpected company news response shape")
    return body


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch TossInvest company news for a stock/company code."
    )
    parser.add_argument("--code", default="A005930", help="TossInvest product code")
    parser.add_argument(
        "--company-code",
        help="Use an already observed company ID for --code without metadata lookup",
    )
    parser.add_argument("--size", type=int, help="Rows to request (numbered 10, cursor 20)")
    parser.add_argument("--pagination", choices=("numbered", "cursor"), default="numbered")
    parser.add_argument("--cursor", help="Returned news.nextCursor for --pagination cursor")
    parser.add_argument("--page", type=int, help="Company-news page number (default 1)")
    parser.add_argument("--key", help="Opaque paging key returned by the previous response")
    parser.add_argument(
        "--order-by",
        choices=sorted(ORDER_BY_VALUES),
        help="Observed company-news ordering selector",
    )
    parser.add_argument("--news-id", help="Also fetch a specific news detail")
    parser.add_argument("--format", choices=["json", "csv"], default="json")
    parser.add_argument("--output", help="Write output to a file")
    args = parser.parse_args()

    payload = fetch_news(
        args.code,
        args.size if args.size is not None else (20 if args.pagination == "cursor" else 10),
        args.news_id,
        page=args.page,
        order_by=args.order_by,
        key=args.key,
        company_code=args.company_code,
        pagination=args.pagination,
        cursor=args.cursor,
    )
    text = (
        api.render_csv(rows_from_payload(payload))
        if args.format == "csv"
        else api.render_json(payload)
    )
    api.emit_output(text, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(api.run_cli(main))
