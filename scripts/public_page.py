#!/usr/bin/env python3
"""Link to a public TossInvest view or read one rendered, logged-out snapshot."""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import tossinvest_api as api

ORIGIN = "https://www.tossinvest.com"
STOCK_VIEWS = {
    "quote": "order",
    "news": "news?menu=news",
    "filings": "news?menu=disclosure",
    "financials": "analytics",
}
TABLES = {
    "index": "종가",
    "index-flow": "기관계",
    "sector-stocks": "시가총액",
    "sector-etfs": "보수비용(연)",
}
PAGED_VIEWS = {*TABLES, "sector-news"}
ITEM_VIEWS = {"news", "filings", "sector-news"}
STATEMENTS = {"income": "손익계산서", "balance": "재무상태표", "cash-flow": "현금흐름표"}
NEWS_SORTS = {"latest": "최신순", "relevant": "관련도순"}
MARKETS = {"KR": "국내", "US": "해외"}
SECTIONS = {
    "index": "일별 시세",
    "index-flow": "일별 순매수 금액",
    "sector-stocks": "주식",
    "sector-etfs": "관련 ETF",
    "sector-news": "관련 뉴스",
}
INDICES = {
    "KGG01P",
    "QGG01P",
    "SPX.CBI",
    "COMP.NAI",
    "RGI..VIX",
    "SOX.NAI",
    "VWAP.KRW-BTC",
    "VWAP.KRW-ETH",
    "VWAP.KRW-XRP",
    "VWAP.KRW-SOL",
}
STOCK_CODE = re.compile(r"[A-Z0-9][A-Z0-9._-]{0,47}")
TICKER = re.compile(r"(?!A[A-Z0-9]{6}$|US[0-9]+$)[A-Z][A-Z0-9.-]{0,14}")
TITLE = re.compile(r"([^|\n]{1,42})\s+\|\s+([^|\n]{1,96})")
PAGE_ERROR = "Public view unavailable or changed. Stop and verify the logged-out page."


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--view", choices=(*STOCK_VIEWS, *TABLES, "sector-news"), required=True)
    parser.add_argument("--code", help="Stock code, display ticker or supported public index")
    parser.add_argument("--tics-id", help="Industry ID from a public sector link")
    parser.add_argument(
        "--nation", choices=("kr", "us"), help="Sector and table market (default kr)"
    )
    parser.add_argument("--page", type=int, help="Visible index or sector table page (1-5)")
    parser.add_argument("--statement", choices=STATEMENTS, help="Statement (default income)")
    parser.add_argument("--period", choices=("quarter", "year"), help="Default quarter")
    parser.add_argument(
        "--order-by", choices=("latest", "relevant"), help="News sort (default latest)"
    )
    parser.add_argument(
        "--limit", type=int, help="Maximum rendered news or filings (1-10, default 5)"
    )
    parser.add_argument(
        "--read", action="store_true", help="Use optional Playwright in a fresh browser"
    )
    api.add_json_format_argument(parser)
    parser.add_argument("--output", help="Write JSON output to a file")
    args = parser.parse_args(argv)
    if args.view not in PAGED_VIEWS and args.page is not None:
        parser.error("--page requires an index or sector view")
    if args.view != "financials" and (args.statement or args.period):
        parser.error("--statement and --period require financials")
    if args.view != "news" and args.order_by:
        parser.error("--order-by requires news")
    if args.view not in ITEM_VIEWS and args.limit is not None:
        parser.error("--limit requires news, sector-news or filings")
    if args.view.startswith("sector-"):
        if args.code or not re.fullmatch(r"[0-9]{1,30}", args.tics_id or ""):
            parser.error("use a numeric --tics-id without --code for sector tables")
    elif not args.code or args.nation or args.tics_id is not None:
        parser.error("this view requires --code and excludes --nation and --tics-id")
    if args.page is not None:
        api.require_int_range("page", args.page, minimum=1, maximum=5)
    if args.limit is not None:
        api.require_int_range("limit", args.limit, minimum=1, maximum=10)
    return args


def page_plan(args: argparse.Namespace) -> dict[str, Any]:
    plan: dict[str, Any] = {"view": args.view}
    if args.view.startswith("sector-"):
        nation = (args.nation or "kr").upper()
        path = f"/sector/{args.tics_id}?nation={nation}"
        plan.update(nation=nation, ticsId=args.tics_id)
    elif args.view in {"index", "index-flow"}:
        if args.view == "index-flow" and args.code not in {"KGG01P", "QGG01P"}:
            raise ValueError("index-flow requires KGG01P or QGG01P")
        if args.code not in INDICES:
            raise ValueError("Unverified or gated index. Use a supported public code.")
        path = f"/indices/{args.code}"
    else:
        code = api.normalize_product_code(args.code)
        if not STOCK_CODE.fullmatch(code):
            raise ValueError("Invalid public product code or ticker")
        path = f"/stocks/{code}/{STOCK_VIEWS[args.view]}"
    if args.view in PAGED_VIEWS:
        plan["page"] = args.page or 1
        controls = [SECTIONS[args.view]]
        if args.view in {"sector-stocks", "sector-etfs"}:
            controls.append(MARKETS[plan["nation"]])
        controls.append(str(plan["page"]))
    elif args.view == "financials":
        plan.update(statement=args.statement or "income", period=args.period or "quarter")
        period = "연간" if plan["period"] == "year" else "분기"
        controls = ["종목정보", "재무", STATEMENTS[plan["statement"]], period]
    elif args.view == "news":
        plan["orderBy"] = args.order_by or "latest"
        controls = ["뉴스 · 공시", "뉴스", NEWS_SORTS[plan["orderBy"]]]
    elif args.view == "filings":
        controls = ["뉴스 · 공시", "공시"]
    else:
        controls = ["차트 · 호가"]
    if args.view in ITEM_VIEWS:
        plan["limit"] = args.limit or 5
    return {**plan, "url": ORIGIN + path, "controls": controls}


def checked_location(plan: dict[str, Any], url: str, *, pending_menu: bool = False) -> str:
    """Allow the site's display-ticker resolution, never a login or another tab."""
    current = urlsplit(url)
    target = urlsplit(plan["url"])
    if current.scheme != "https" or current.netloc != "www.tossinvest.com":
        raise RuntimeError(PAGE_ERROR)
    if current.path != target.path:
        match = re.fullmatch(r"/stocks/([A-Z][A-Z0-9.-]{0,14})/([a-z]+)", target.path)
        if (
            not match
            or not TICKER.fullmatch(match[1])
            or not re.fullmatch(r"/stocks/US[0-9]+/" + match[2], current.path)
        ):
            raise RuntimeError(PAGE_ERROR)
    query = parse_qs(current.query, keep_blank_values=True)
    if "contentType" in query or "contentParams" in query:
        raise RuntimeError(PAGE_ERROR)
    if plan["view"] in ("news", "filings"):
        menu = query.get("menu", ["news"])
        resolving = pending_menu and "menu" not in query and current.path != target.path
        if not resolving and menu != parse_qs(target.query)["menu"]:
            raise RuntimeError(PAGE_ERROR)
    if plan["view"].startswith("sector-") and query.get("nation") != [plan["nation"]]:
        raise RuntimeError(PAGE_ERROR)
    return current.path


def item_link(href: str, path: str, kind: str, *, nation: str | None = None) -> str:
    """Keep only the verified public overlay fields. Never visit returned links."""
    u = urlsplit(href)
    if u.scheme != "https" or u.netloc != "www.tossinvest.com" or u.path != path:
        raise RuntimeError("Unexpected item link")
    query = parse_qs(u.query, keep_blank_values=True)
    if nation is not None:
        if nation not in {"KR", "US"} or query.get("nation") != [nation] or kind != "news":
            raise RuntimeError("Unexpected sector link")
        context = {"nation": nation, "tics-id": path.rsplit("/", 1)[1]}
    else:
        context = {"menu": kind}
    if query.get("contentType") != [kind] or len(query.get("contentParams", [])) != 1:
        raise RuntimeError("Unexpected item link parameters")
    raw = query["contentParams"][0]
    if len(raw) > 1024:
        raise RuntimeError("Oversize item link")
    try:
        data = json.loads(raw)
        params = {"id": api.public_item_id("id", data["id"])}
        if kind == "disclosure":
            params["companyCode"] = api.validate_company_code(data["companyCode"])
            item = data.get("reportItem")
            if item in ("", None):
                params["reportItem"] = ""
            else:
                params["reportItem"] = api.public_item_id("reportItem", item)
    except ValueError, TypeError, KeyError, RecursionError:
        raise RuntimeError("Invalid public overlay identifier") from None
    return (
        ORIGIN
        + path
        + "?"
        + urlencode(
            {
                **context,
                "contentType": kind,
                "contentParams": json.dumps(params, separators=(",", ":")),
            }
        )
    )


def read_items(page: Any, plan: dict[str, Any]) -> dict[str, Any]:
    kind = "disclosure" if plan["view"] == "filings" else "news"
    # Resolving a ticker such as NVDA can drop the menu and reopen News.
    if kind == "disclosure" and "menu" not in parse_qs(urlsplit(page.url).query):
        resolved = checked_location(plan, page.url, pending_menu=True)
        page.locator(
            f'[role=listitem] a[href*="{resolved}?"][href*="contentType=news"]'
        ).first.wait_for()
        page.get_by_text("공시", exact=True).click()
    sector_news = plan["view"] == "sector-news"
    if sector_news:
        section = page.locator("section").filter(has=page.get_by_text("관련 뉴스", exact=True))
    else:
        section = page.locator('[data-testid="virtuoso-item-list"]')
    anchors = section.locator(f'[role=listitem] a[aria-label][href*="contentType={kind}"]')
    anchors.first.wait_for()
    if sector_news:
        select_page(section, section.get_by_role("listitem").first, plan["page"])
    elif kind == "news":
        label = NEWS_SORTS[plan["orderBy"]]
        tab = page.get_by_role("tab", name=label, exact=True)
        if tab.get_attribute("aria-selected") != "true":
            previous = anchors.first.element_handle()
            tab.click()
            previous.wait_for_element_state("hidden")
            anchors.first.wait_for()
        if tab.get_attribute("aria-selected") != "true":
            raise RuntimeError("Could not verify the selected news order")
    path = checked_location(plan, page.url)
    visible = anchors.evaluate_all(
        """(links, limit) => links.filter(a => a.getClientRects().length).slice(0,limit)
           .map(a => [a.ariaLabel, a.href, a.closest('[role=listitem]').innerText.split('\\n').filter(Boolean)])""",
        plan["limit"],
    )
    items = []
    for label, href, lines in visible:
        if not label or not lines:
            raise RuntimeError(PAGE_ERROR)
        item = {"title": label[:300], "url": item_link(href, path, kind, nation=plan.get("nation"))}
        if kind == "disclosure":
            item["displayDate"] = lines[0][:32]
            if len(lines) > 2:
                item["description"] = lines[-1][:300]
        else:
            item["sourceAndTime"] = lines[0 if sector_news else -1][:100]
        items.append(item)
    if not items:
        raise RuntimeError(PAGE_ERROR)
    return {"items": items, "renderedCount": len(items)}


def read_grid(grid: Any) -> dict[str, Any]:
    grid.locator('[role="rowheader"]').first.wait_for()
    matrix = grid.locator('[role="row"]').evaluate_all(
        """rows => rows.slice(0,51).map(row => Array.from(row.children)
           .filter(c => ['columnheader','rowheader','gridcell'].includes(c.getAttribute('role')))
           .map(c => c.innerText.trim().slice(0,160)))"""
    )
    result = table_data(matrix)
    section = grid.locator("xpath=ancestor::section[1]")
    unit = re.search(r"^단위\s*:\s*([^\n]{1,48})$", section.inner_text()[:300], re.M)
    if unit:
        result["unit"] = unit[1]
    return result


def table_data(matrix: list[list[str]]) -> dict[str, Any]:
    # The daily flow table has a two-level heading, with seven institution columns.
    if len(matrix) >= 3 and "기관 상세" in matrix[0]:
        header, group, *rows = matrix
        if len(group) != 7:
            raise RuntimeError("Unexpected institution header")
        i = header.index("기관 상세")
        matrix = [header[:i] + group + header[i + 1 :], *rows]
    if len(matrix) < 2 or len(matrix[0]) < 2 or any(len(r) != len(matrix[0]) for r in matrix):
        raise RuntimeError("Unexpected public table layout")
    if all(not row[-1] for row in matrix):
        matrix = [row[:-1] for row in matrix]
    return {"columns": matrix[0], "rows": matrix[1:]}


def read_statement(page: Any, plan: dict[str, Any]) -> dict[str, Any]:
    page.get_by_text("재무", exact=True).click()
    radio = page.get_by_role("radio", name=STATEMENTS[plan["statement"]], exact=True)
    radio.scroll_into_view_if_needed()
    section = radio.locator("xpath=ancestor::section[1]")
    radio.click()
    grid = section.get_by_role("grid").filter(has=page.get_by_text("항목", exact=True))
    marker = {"balance": "자산", "cash-flow": "현금흐름", "income": "이익"}[plan["statement"]]
    grid.get_by_role("rowheader").filter(has_text=marker).first.wait_for()
    if plan["period"] == "year":
        section.get_by_role("button", name="분기", exact=True).click()
        page.get_by_text("연간", exact=True).click()
        grid.get_by_role("columnheader", name=re.compile(r"^[0-9]{4}년$")).first.wait_for()
    result = read_grid(grid)
    dated = r"[0-9]{4}년" if plan["period"] == "year" else r"[0-9]{2}년 [0-9]{1,2}월"
    if radio.get_attribute("aria-checked") != "true" or not all(
        re.fullmatch(dated, label) for label in result["columns"][1:]
    ):
        raise RuntimeError("Could not verify the selected statement and period")
    return result


def select_page(section: Any, first: Any, number: int) -> None:
    from playwright.sync_api import expect

    if number == 1:
        return
    button = section.get_by_role("button", name=str(number), exact=True)
    previous = first.inner_text().strip()
    button.click()
    expect(button).to_have_attribute("aria-current", "true")
    expect(first).not_to_have_text(previous, use_inner_text=True)
    if first.inner_text().strip() == previous:
        raise RuntimeError("Could not verify the table page change")


def read_table_page(page: Any, plan: dict[str, Any]) -> dict[str, Any]:
    from playwright.sync_api import expect

    column = TABLES[plan["view"]]
    grid = page.get_by_role("grid").filter(
        has=page.get_by_role("columnheader").filter(has_text=column)
    )
    first = grid.get_by_role("rowheader").first
    first.wait_for()
    section = grid.locator("xpath=ancestor::section[1]")
    sector = plan["view"].startswith("sector-")
    if sector:
        # Related ETFs default to ALL even on a US sector page.
        name = MARKETS[plan["nation"]]
        market = section.get_by_role("radio", name=name, exact=True)
        if market.get_attribute("aria-checked") != "true":
            table = plan["view"].removeprefix("sector-")
            path = f"/api/v2/dashboard/wts/overview/tics/{plan['ticsId']}/{table}"
            with page.expect_response(
                lambda r: (
                    r.request.method == "POST"
                    and r.url == "https://wts-info-api.tossinvest.com" + path
                )
            ) as event:
                market.click()
            if not event.value.ok or event.value.finished():
                raise RuntimeError(PAGE_ERROR)
            expect(market).to_have_attribute("aria-checked", "true")
    select_page(section, first, plan["page"])
    result = read_grid(grid)
    if plan["view"] == "index-flow" and not result.get("unit"):
        raise RuntimeError("Missing investor flow unit")
    if sector:
        expected = 1 + (plan["page"] - 1) * 10
        rank = result["rows"][0][0].split("\n")[0]
        if rank != str(expected) or market.get_attribute("aria-checked") != "true":
            raise RuntimeError("Could not verify the market or first sector rank")
    return result


def open_view(page: Any, plan: dict[str, Any]) -> str:
    page.set_default_timeout(8000)
    page.set_default_navigation_timeout(18000)

    def guard(response: Any) -> None:
        host = urlsplit(response.url).hostname or ""
        if (
            response.status in (403, 429)
            and host.endswith(".tossinvest.com")
            and not page.is_closed()
        ):
            page.close()

    page.on("response", guard)
    response = page.goto(plan["url"], wait_until="domcontentloaded")
    if not response or response.status != 200:
        raise RuntimeError(PAGE_ERROR)
    target = urlsplit(plan["url"]).path
    checked_location(plan, page.url, pending_menu=True)
    if plan["view"] in STOCK_VIEWS:
        code = target.split("/")[2]
        if TICKER.fullmatch(code):
            suffix = target.rsplit("/", 1)[1]
            page.wait_for_url(
                re.compile(r"^https://www\.tossinvest\.com/stocks/US\d+/" + suffix + r"(?:\?|$)")
            )
            page.get_by_text(code, exact=True).first.wait_for()
    return checked_location(plan, page.url, pending_menu=True)


def read_browser_view(page: Any, plan: dict[str, Any]) -> dict[str, Any]:
    opened_path = open_view(page, plan)
    result: dict[str, Any]
    if plan["view"] == "financials":
        result = read_statement(page, plan)
    elif plan["view"] in TABLES:
        result = read_table_page(page, plan)
    elif plan["view"] in ITEM_VIEWS:
        result = read_items(page, plan)
    else:
        page.wait_for_function(r"() => /\d.*%\s*\|\s*\S/.test(document.title)")
        match = TITLE.fullmatch(page.title())
        if not match or not re.search(r"\d.*%$", match[1]):
            raise RuntimeError(PAGE_ERROR)
        result = {"name": match[2], "displayQuote": match[1]}
    resolved = checked_location(plan, page.url)
    if resolved != opened_path:
        raise RuntimeError(PAGE_ERROR)
    if plan["view"] in STOCK_VIEWS:
        product = resolved.split("/")[2]
        if re.fullmatch(r"A[0-9][0-9A-Z]{5}|US[0-9]{6,25}", product):
            result["productCode"] = product
    url = ORIGIN + resolved
    if "?" in plan["url"]:
        url += "?" + urlsplit(plan["url"]).query
    return {
        **plan,
        "url": url,
        "source": "logged-out-page",
        "resolvedPath": resolved,
        "readAt": datetime.now(UTC).isoformat(timespec="seconds"),
        **result,
    }


@contextmanager
def fresh_page() -> Iterator[Any]:
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise RuntimeError(
            "Reading the page requires Playwright and Chromium. See the cookbook."
        ) from None
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch()
            except Error:
                raise RuntimeError(
                    "Could not open Chromium. Check the Playwright installation."
                ) from None
            try:
                page = browser.new_page(
                    locale="ko-KR",
                    timezone_id="Asia/Seoul",
                    viewport={"width": 1490, "height": 928},
                    accept_downloads=False,
                )
                yield page
            finally:
                browser.close()
    except AssertionError, Error:
        raise RuntimeError(PAGE_ERROR) from None


def read_page(plan: dict[str, Any]) -> dict[str, Any]:
    with fresh_page() as page:
        return read_browser_view(page, plan)


def main() -> int:
    args = parse_args()
    plan = page_plan(args)
    data = read_page(plan) if args.read else plan
    api.emit_output(api.render_json(data), args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(api.run_cli(main))
