#!/usr/bin/env python3
"""Shared helpers for read-only TossInvest web API scripts."""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import socket
import sys
import traceback
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path
from typing import Any

BASE_URL = "https://wts-info-api.tossinvest.com"
DEFAULT_TIMEOUT = 30
CERT_BASE_URL = "https://wts-cert-api.tossinvest.com"
# Local memory bound, not a server response-size limit.
MAX_RESPONSE_BYTES = 16 * 1024 * 1024

_ALLOWED_INFO_PREFIXES = ("/api/v1/", "/api/v2/", "/api/v3/", "/api/v4/")
_CALENDAR_CERT_EXACT_PATHS = (
    "/api/v1/calendar/ai-summary/key-events",
    "/api/v1/nova-calendar/ai/analysis/indicators",
    "/api/v1/nova-calendar/ai/summary/weekly",
    "/api/v2/dashboard/wts/overview/calendar/economic-events",
)
_SCREENER_METADATA_PATHS = (
    "/api/v1/screener/filters/base",
    "/api/v1/screener/filters/range",
)
_CALENDAR_MONTHLY_PATTERN = re.compile(r"^/api/v4/calendar/monthly/\d{4}-(0[1-9]|1[0-2])$")
_CALENDAR_INDEX_MONTHLY_PATTERN = re.compile(
    r"^/api/v4/calendar/monthly/\d{4}-(0[1-9]|1[0-2])/index$"
)
_CALENDAR_ECONOMIC_INDICATOR_PATTERN = re.compile(
    r"^/api/v1/calendar/economic-indicators/[A-Z0-9_.=-]{2,48}$"
)
_PUBLIC_PRODUCT_CODE_PATTERN = r"[A-Z0-9._-]{2,48}"
_DIGIT_ID_PATTERN = r"[0-9]{1,30}"
_PUBLIC_CERT_COMMENT_REPLIES_PATTERNS = (
    re.compile(rf"^/api/v1/comments/{_DIGIT_ID_PATTERN}/replies$"),
    re.compile(rf"^/api/v2/comments/{_DIGIT_ID_PATTERN}/replies$"),
)
_PUBLIC_CERT_SOCIAL_PATTERNS = (
    re.compile(rf"^/api/v1/boards/STOCK/{_PUBLIC_PRODUCT_CODE_PATTERN}/related$"),
    re.compile(rf"^/api/v1/community/board/{_PUBLIC_PRODUCT_CODE_PATTERN}/recommend-profiles$"),
)
_PUBLIC_CERT_PRODUCT_STATUS_PATTERNS = (
    re.compile(rf"^/api/v1/stock-infos/{_PUBLIC_PRODUCT_CODE_PATTERN}/red-flags$"),
    re.compile(rf"^/api/v1/trading/analysis/productCode/{_PUBLIC_PRODUCT_CODE_PATTERN}$"),
    re.compile(rf"^/api/v3/trading/order/{_PUBLIC_PRODUCT_CODE_PATTERN}/trading-status$"),
)
_DATE_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
_DATE_TIME_PATTERN = re.compile(
    r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])T([01]\d|2[0-3]):[0-5]\d:[0-5]\d$"
)
_RIC_PATTERN = re.compile(r"^[A-Z0-9_.=-]{2,48}$")
_ALLOWED_CERT_EXACT_PATHS = (
    *_CALENDAR_CERT_EXACT_PATHS,
    *_SCREENER_METADATA_PATHS,
    "/api/v1/dashboard/wts/overview/rankings/by-investors",
    "/api/v1/dashboard/wts/overview/indicator/bond",
    "/api/v1/dashboard/wts/overview/indicator/commodity",
    "/api/v1/dashboard/wts/overview/indicator/index",
    "/api/v1/screener/screen/count",
    "/api/v2/dashboard/wts/overview/ranking",
    "/api/v2/screener/presets/common",
    "/api/v2/screener/screen",
    "/api/v2/screener/screen/search/modal",
    "/api/v3/dashboard/wts/overview/indicator/mini-chart",
)
_PUBLIC_CERT_EXACT_READ_PATHS = (
    "/api/v1/boards/popular-follower",
    "/api/v1/community/top-rankings/TOP_10_FOLLOWING_INCREASE",
    "/api/v1/community/top-rankings/TOP_10_PROFIT_ROSS_AMOUNT",
    "/api/v4/dashboard/wts/overview/indicator",
    "/api/v4/feed/recommend/ranking-posts",
)
_ALLOWED_CERT_PATH_PATTERNS = (
    _CALENDAR_MONTHLY_PATTERN,
    _CALENDAR_INDEX_MONTHLY_PATTERN,
    _CALENDAR_ECONOMIC_INDICATOR_PATTERN,
)
_DENIED_PATH_MARKERS = (
    "/account",
    "/accounts",
    "/authentication",
    "/balance",
    "/holding",
    "/holdings",
    "/login",
    "/order/",
    "/orderable",
    "/orders",
    "/trading/order",
    "/transfer",
)
_DENIED_KEY_MARKERS = (
    "account",
    "authorization",
    "auth",
    "balance",
    "cookie",
    "customer",
    "holding",
    "holdings",
    "orderable",
    "personal",
    "token",
    "transfer",
)
_DENIED_EXACT_KEYS = {"ci"}


def no_redirect_handler() -> Any:
    # Defer the base class lookup: urllib's email dependency may import this
    # directory's calendar.py while urllib.request is still initializing.
    class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
        def http_error_302(self, req: Any, fp: Any, code: int, msg: str, headers: Any) -> None:
            # Reject before urllib parses Location; callers close the HTTPError response.
            raise urllib.error.HTTPError(req.full_url, code, "Redirect blocked", headers, fp)

        http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302

    return NoRedirectHandler()


def normalize_product_code(code: str) -> str:
    value = code.strip().upper()
    if value.isdigit() and len(value) == 6:
        return f"A{value}"
    return value


def to_company_code(code: str) -> str:
    value = code.strip().upper()
    if len(value) == 7 and value.startswith("A") and value[1:].isdigit():
        return value[1:]
    return value


def validate_company_code(company_code: str) -> str:
    """Validate a public company identifier without changing its case."""
    if not isinstance(company_code, str):
        raise ValueError("company-code must be a public identifier string")
    value = company_code.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value):
        raise ValueError("company-code must be a 1-64 character public identifier")
    return value


def company_code_path_segment(company_code: str) -> str:
    """Encode a company ID; retain the existing numeric KR stock-code shorthand."""
    value = validate_company_code(company_code)
    if re.fullmatch(r"[Aa][0-9]{6}", value):
        value = value[1:]
    return urllib.parse.quote(value, safe="")


def public_item_id(name: str, value: str) -> str:
    """One public news or disclosure identifier. Preserve case and literal colons."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,159}", value):
        raise ValueError(f"{name} must be a public identifier from the selected item")
    return value


def paging_value(name: str, value: str | None) -> str | None:
    if value is not None and (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 512
        or not value.isprintable()
    ):
        raise ValueError(f"{name} must be 1-512 characters without control characters")
    return value


def chart_cursor(value: str | None, *, name: str = "chart cursor") -> str | None:
    """Preserve a returned nextDateTime including offset and fractional precision."""
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except TypeError, ValueError:
        raise ValueError(f"{name} must be an ISO 8601 datetime with timezone") from None
    if parsed.tzinfo is None:
        raise ValueError(f"{name} must include a timezone")
    if not value.isprintable() or "T" not in value:
        raise ValueError(f"{name} must match the returned nextDateTime")
    return value


def resolve_company_code(code: str, *, company_code: str | None = None) -> str:
    """Resolve every product or symbol through authoritative public stock metadata."""
    if not isinstance(code, str):
        raise ValueError("code must be a public product code or display symbol")
    normalized_code = normalize_product_code(code)
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{0,47}", normalized_code):
        raise ValueError("code must be a public product code or display symbol")
    if company_code is not None:
        return validate_company_code(company_code)
    info = get_result(
        "/api/v2/stock-infos/code-or-symbol/" + urllib.parse.quote(normalized_code, safe="")
    )
    if not isinstance(info, dict):
        raise RuntimeError("Unexpected TossInvest response: stock metadata is not an object")
    try:
        return validate_company_code(info.get("companyCode"))
    except ValueError:
        raise RuntimeError(
            "Unexpected TossInvest response: stock metadata has no valid companyCode"
        ) from None


def build_path(path: str, params: dict[str, Any] | None = None) -> str:
    if not params:
        return path
    validate_no_sensitive_keys(params)
    query = urllib.parse.urlencode(
        {key: _query_value(value) for key, value in params.items() if value is not None}
    )
    if not query:
        return path
    return f"{path}?{query}"


def read_response_bytes(response: Any, *, limit: int) -> bytes:
    """Bound the read and reject incomplete HTTP framing without exposing the body."""
    # Keep HTTP imports lazy for the urllib/calendar shadowing import path.
    import http.client

    message = "Incomplete or invalid TossInvest HTTP response; stop and reverify the endpoint"
    try:
        raw = response.read(limit + 1)
    except http.client.HTTPException:
        raise RuntimeError(message) from None
    # read(amt) permits early EOF with Content-Length. Chunked and close-delimited
    # responses have length=None; oversized responses remain the caller's error.
    remaining = getattr(response, "length", None)
    if len(raw) <= limit and isinstance(remaining, int) and remaining > 0:
        raise RuntimeError(message)
    return raw


def request_json(
    path: str,
    *,
    method: str = "GET",
    body: Any | None = None,
    base_url: str = BASE_URL,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    # Keep protocol imports lazy for the urllib/calendar shadowing import path.
    import http.client

    validate_request_target(base_url, path)
    if body is not None:
        validate_no_sensitive_keys(body)
    validate_request_usage(base_url, path, method, body)
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        base_url + path,
        data=data,
        headers={
            "Accept": "application/json, text/plain, */*",
            "Origin": "https://www.tossinvest.com",
            "Referer": "https://www.tossinvest.com/",
            "User-Agent": "Mozilla/5.0 tossinvest-api-skill/1.0",
            **({"Content-Type": "application/json"} if data is not None else {}),
        },
        method=method,
    )
    try:
        opener = urllib.request.build_opener(no_redirect_handler())
        with opener.open(req, timeout=timeout) as resp:
            raw_content = read_response_bytes(resp, limit=MAX_RESPONSE_BYTES)
            if len(raw_content) > MAX_RESPONSE_BYTES:
                raise RuntimeError(
                    f"TossInvest API response exceeded the local {MAX_RESPONSE_BYTES}-byte limit "
                    f"for {method} {path}; stop and reverify the endpoint"
                )
            try:
                payload = json.loads(raw_content.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RuntimeError(
                    f"TossInvest API returned non-JSON content for {method} {path}; reverify the endpoint"
                ) from exc
            if not isinstance(payload, dict):
                raise RuntimeError(
                    f"Unexpected TossInvest response for {method} {path}: "
                    "top-level JSON must be an object; reverify the endpoint"
                )
            return payload
    except urllib.error.HTTPError as exc:
        try:
            message = _http_error_message(exc, method, path)
        finally:
            exc.close()
        # HTTPError.msg may echo an untrusted redirect location or other server
        # details. Keep debug tracebacks from exposing that original exception.
        raise RuntimeError(message) from None
    except OSError, http.client.HTTPException:
        raise RuntimeError(
            f"TossInvest API request failed for {method} {path}; reverify the endpoint"
        ) from None


def result_or_raise(payload: dict[str, Any]) -> Any:
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected TossInvest response: top-level JSON must be an object")
    if "result" not in payload:
        raise RuntimeError("Unexpected TossInvest response: missing top-level result")
    return payload["result"]


def _http_error_message(exc: urllib.error.HTTPError, method: str, path: str) -> str:
    # Error pages can echo credentials or contain untrusted markup. Do not read
    # or emit them; status and the validated request identify the failed lookup.
    message = f"TossInvest API returned HTTP {exc.code} for {method} {path}"
    if exc.code == 400:
        message += "; verify the inputs and check the matching logged-out web page"
    if 300 <= exc.code < 400:
        message += "; redirect blocked; stop and reverify the public endpoint"
    if exc.code in {403, 429}:
        message += (
            " stop automated retries; do not bypass rate limit or anti-bot checks; "
            "reverify the endpoint from current public browser traffic before trying again"
        )
    return message


def get_result(path: str, **kwargs: Any) -> Any:
    return result_or_raise(request_json(path, **kwargs))


def validate_request_target(base_url: str, path: str) -> None:
    parsed_base = urllib.parse.urlsplit(base_url)
    if (
        parsed_base.scheme != "https"
        or parsed_base.path
        or "?" in base_url
        or "#" in base_url
        or parsed_base.username is not None
        or parsed_base.password is not None
    ):
        raise RuntimeError("Blocked TossInvest endpoint: base URL must be an HTTPS origin only")
    host = parsed_base.netloc.lower()
    parsed_path = urllib.parse.urlsplit(path)
    if parsed_path.scheme or parsed_path.netloc:
        raise RuntimeError("Blocked TossInvest endpoint: path must be relative")
    if parsed_path.fragment:
        raise RuntimeError("Blocked TossInvest endpoint: path must not contain a fragment")
    request_path = _validation_path(parsed_path.path)
    query_pairs = urllib.parse.parse_qsl(parsed_path.query, keep_blank_values=True)
    if parsed_path.query:
        validate_no_sensitive_keys({key: value for key, value in query_pairs})
    lowered_path = request_path.lower()
    is_cert_host = host == urllib.parse.urlsplit(CERT_BASE_URL).netloc

    if is_cert_host and _is_public_cert_read_path(request_path):
        _validate_public_cert_query(request_path, query_pairs)
        return

    if is_cert_host and request_path in _SCREENER_METADATA_PATHS and query_pairs:
        raise RuntimeError(
            "Blocked TossInvest endpoint: screener metadata routes do not accept query parameters"
        )

    for marker in _DENIED_PATH_MARKERS:
        if marker in lowered_path:
            raise RuntimeError(f"Blocked TossInvest endpoint: denied path marker {marker}")

    if host == urllib.parse.urlsplit(BASE_URL).netloc:
        if request_path.startswith(_ALLOWED_INFO_PREFIXES):
            return
        raise RuntimeError(
            f"Blocked TossInvest endpoint: {request_path} is not in the approved info-api prefixes"
        )

    if is_cert_host:
        if _is_calendar_cert_path(request_path):
            _validate_calendar_cert_query(request_path, query_pairs)
            return
        if request_path in _ALLOWED_CERT_EXACT_PATHS or any(
            pattern.fullmatch(request_path) for pattern in _ALLOWED_CERT_PATH_PATTERNS
        ):
            return
        raise RuntimeError(
            f"Blocked TossInvest endpoint: {request_path} is not an approved cert-api endpoint"
        )

    raise RuntimeError(f"Blocked TossInvest endpoint: unapproved host {host}")


def validate_request_usage(
    base_url: str,
    path: str,
    method: str,
    body: Any | None,
) -> None:
    parsed_base = urllib.parse.urlsplit(base_url)
    if parsed_base.netloc.lower() != urllib.parse.urlsplit(CERT_BASE_URL).netloc:
        return
    request_path = _validation_path(urllib.parse.urlsplit(path).path)
    if _is_public_cert_read_path(request_path):
        if method.upper() != "GET":
            raise RuntimeError("Blocked TossInvest endpoint: public cert read routes must use GET")
        if body is not None:
            raise RuntimeError(
                "Blocked TossInvest endpoint: public cert read routes do not accept request bodies"
            )
        return
    if request_path in _SCREENER_METADATA_PATHS:
        _validate_screener_metadata_usage(request_path, method, body)
        return
    if not _is_calendar_cert_path(request_path):
        return
    method = method.upper()
    if _CALENDAR_MONTHLY_PATTERN.fullmatch(
        request_path
    ) or _CALENDAR_INDEX_MONTHLY_PATTERN.fullmatch(request_path):
        if method != "POST":
            raise RuntimeError("Blocked TossInvest endpoint: monthly calendar route must use POST")
        if body != {}:
            raise RuntimeError(
                "Blocked TossInvest endpoint: monthly calendar route requires an empty JSON body"
            )
    elif method != "GET":
        raise RuntimeError("Blocked TossInvest endpoint: calendar summary routes must use GET")
    elif body is not None:
        raise RuntimeError(
            "Blocked TossInvest endpoint: calendar summary routes do not accept request bodies"
        )
    if body is not None and body != {}:
        raise RuntimeError(
            "Blocked TossInvest endpoint: calendar routes do not accept request body fields"
        )


def _validate_screener_metadata_usage(request_path: str, method: str, body: Any | None) -> None:
    if method.upper() != "POST":
        raise RuntimeError("Blocked TossInvest endpoint: screener metadata routes must use POST")
    if not isinstance(body, dict):
        raise RuntimeError("Blocked TossInvest endpoint: screener metadata requires a JSON body")
    if body.get("nation") not in {"kr", "us"}:
        raise RuntimeError("Blocked TossInvest endpoint: screener metadata nation must be kr or us")
    if request_path.endswith("/base"):
        if set(body) != {"filterId", "nation"} or not _is_safe_public_identifier(
            body.get("filterId")
        ):
            raise RuntimeError(
                "Blocked TossInvest endpoint: screener base metadata requires filterId and nation"
            )
        return
    if set(body) != {"filter", "nation"} or not isinstance(body.get("filter"), dict):
        raise RuntimeError(
            "Blocked TossInvest endpoint: screener range metadata requires filter and nation"
        )
    filter_body = body["filter"]
    if set(filter_body) != {"id", "conditions"} or not _is_safe_public_identifier(
        filter_body.get("id")
    ):
        raise RuntimeError("Blocked TossInvest endpoint: unsupported screener range filter shape")
    conditions = filter_body.get("conditions")
    if not isinstance(conditions, list) or len(conditions) > 20:
        raise RuntimeError("Blocked TossInvest endpoint: unsupported screener range conditions")
    for condition in conditions:
        if not isinstance(condition, dict) or not set(condition).issubset({"id", "type", "value"}):
            raise RuntimeError("Blocked TossInvest endpoint: unsupported screener range condition")
        if not _is_safe_public_identifier(condition.get("id")) or not _is_safe_public_identifier(
            condition.get("type")
        ):
            raise RuntimeError("Blocked TossInvest endpoint: unsupported screener range condition")


def _is_safe_public_identifier(value: Any) -> bool:
    if not isinstance(value, str) or not (1 <= len(value) <= 128):
        return False
    return all(char.isalnum() or char in "._-" for char in value)


def _is_calendar_cert_path(request_path: str) -> bool:
    return request_path in _CALENDAR_CERT_EXACT_PATHS or bool(
        _CALENDAR_MONTHLY_PATTERN.fullmatch(request_path)
        or _CALENDAR_INDEX_MONTHLY_PATTERN.fullmatch(request_path)
        or _CALENDAR_ECONOMIC_INDICATOR_PATTERN.fullmatch(request_path)
    )


def _is_public_cert_read_path(request_path: str) -> bool:
    return (
        request_path == "/api/v4/comments"
        or request_path in _PUBLIC_CERT_EXACT_READ_PATHS
        or any(pattern.fullmatch(request_path) for pattern in _PUBLIC_CERT_COMMENT_REPLIES_PATTERNS)
        or any(pattern.fullmatch(request_path) for pattern in _PUBLIC_CERT_SOCIAL_PATTERNS)
        or any(pattern.fullmatch(request_path) for pattern in _PUBLIC_CERT_PRODUCT_STATUS_PATTERNS)
    )


def _validate_public_cert_query(request_path: str, pairs: list[tuple[str, str]]) -> None:
    if request_path == "/api/v4/comments":
        params = _single_query_params(pairs)
        allowed = {"subjectType", "subjectId", "commentSortType", "lastCommentId"}
        if set(params) - allowed:
            raise RuntimeError(
                "Blocked TossInvest endpoint: unexpected query parameters for public comments"
            )
        required = {"subjectType", "subjectId", "commentSortType"}
        if not required.issubset(params):
            raise RuntimeError(
                "Blocked TossInvest endpoint: public comments require subjectType, subjectId, and commentSortType"
            )
        if params["subjectType"] not in {"STOCK", "LOUNGE"}:
            raise RuntimeError(
                "Blocked TossInvest endpoint: unsupported public comment subjectType"
            )
        subject_type = params["subjectType"]
        subject_id = params["subjectId"]
        if subject_type == "STOCK" and (
            subject_id.startswith("LOUNGE_")
            or not re.fullmatch(_PUBLIC_PRODUCT_CODE_PATTERN, subject_id)
        ):
            raise RuntimeError("Blocked TossInvest endpoint: unsupported public comment subjectId")
        if subject_type == "LOUNGE" and not re.fullmatch(r"LOUNGE_\d{1,30}", subject_id):
            raise RuntimeError("Blocked TossInvest endpoint: unsupported public comment subjectId")
        if params["commentSortType"] not in {"POPULAR", "RECENT"}:
            raise RuntimeError("Blocked TossInvest endpoint: unsupported public commentSortType")
        if "lastCommentId" in params and not re.fullmatch(
            _DIGIT_ID_PATTERN, params["lastCommentId"]
        ):
            raise RuntimeError("Blocked TossInvest endpoint: lastCommentId must contain digits")
        return

    if request_path == "/api/v4/feed/recommend/ranking-posts":
        params = _single_query_params(pairs)
        if set(params) - {"lastRecommendId"}:
            raise RuntimeError(
                "Blocked TossInvest endpoint: unexpected query parameters for public feed ranking"
            )
        if "lastRecommendId" in params and not re.fullmatch(
            r"[A-Za-z0-9._:-]{1,128}", params["lastRecommendId"]
        ):
            raise RuntimeError("Blocked TossInvest endpoint: unsupported lastRecommendId")
        return

    if _PUBLIC_CERT_COMMENT_REPLIES_PATTERNS[0].fullmatch(request_path):
        params = _single_query_params(pairs)
        if set(params) - {"lastReplyId"}:
            raise RuntimeError(
                "Blocked TossInvest endpoint: unexpected query parameters for public replies"
            )
        if "lastReplyId" in params and not re.fullmatch(_DIGIT_ID_PATTERN, params["lastReplyId"]):
            raise RuntimeError("Blocked TossInvest endpoint: lastReplyId must contain digits")
        return

    if _PUBLIC_CERT_COMMENT_REPLIES_PATTERNS[1].fullmatch(request_path):
        params = _single_query_params(pairs)
        if set(params) - {"replySortType", "lastCommentId", "lastLikeCount"}:
            raise RuntimeError(
                "Blocked TossInvest endpoint: unexpected query parameters for public v2 replies"
            )
        if "replySortType" in params and params["replySortType"] not in {
            "POPULAR",
            "NEWEST",
            "OLDEST",
        }:
            raise RuntimeError("Blocked TossInvest endpoint: unsupported replySortType")
        if ("lastCommentId" in params) != ("lastLikeCount" in params):
            raise RuntimeError(
                "Blocked TossInvest endpoint: v2 reply cursor requires lastCommentId and lastLikeCount"
            )
        for name in ("lastCommentId", "lastLikeCount"):
            if name in params and not re.fullmatch(_DIGIT_ID_PATTERN, params[name]):
                raise RuntimeError(f"Blocked TossInvest endpoint: {name} must contain digits")
        return

    if pairs:
        raise RuntimeError(
            "Blocked TossInvest endpoint: public cert read route does not accept query parameters"
        )


def _validate_calendar_cert_query(request_path: str, pairs: list[tuple[str, str]]) -> None:
    if _CALENDAR_INDEX_MONTHLY_PATTERN.fullmatch(request_path):
        params = _single_query_params(pairs)
        if set(params) != {"countryType"}:
            raise RuntimeError(
                "Blocked TossInvest endpoint: unexpected query parameters for index calendar route"
            )
        if params["countryType"] not in {"kr", "us"}:
            raise RuntimeError("Blocked TossInvest endpoint: countryType must be kr or us")
        return

    if _CALENDAR_ECONOMIC_INDICATOR_PATTERN.fullmatch(request_path):
        params = _single_query_params(pairs)
        if set(params) != {"announceDate"}:
            raise RuntimeError(
                "Blocked TossInvest endpoint: unexpected query parameters for calendar economic indicator route"
            )
        if not _DATE_PATTERN.fullmatch(params["announceDate"]):
            raise RuntimeError("Blocked TossInvest endpoint: announceDate must be YYYY-MM-DD")
        if not _is_valid_date(params["announceDate"]):
            raise RuntimeError(
                "Blocked TossInvest endpoint: announceDate must be a valid calendar date"
            )
        return

    if request_path == "/api/v1/nova-calendar/ai/analysis/indicators":
        params = _single_query_params(pairs)
        if set(params) != {"announceDateTime", "ricId"}:
            raise RuntimeError(
                "Blocked TossInvest endpoint: unexpected query parameters for calendar AI analysis route"
            )
        if not _DATE_TIME_PATTERN.fullmatch(params["announceDateTime"]):
            raise RuntimeError(
                "Blocked TossInvest endpoint: announceDateTime must be YYYY-MM-DDTHH:MM:SS"
            )
        if not _is_valid_datetime(params["announceDateTime"]):
            raise RuntimeError(
                "Blocked TossInvest endpoint: announceDateTime must be a valid calendar datetime"
            )
        if not _RIC_PATTERN.fullmatch(params["ricId"]):
            raise RuntimeError("Blocked TossInvest endpoint: ricId is not an approved RIC shape")
        return

    if pairs:
        raise RuntimeError(
            "Blocked TossInvest endpoint: calendar routes do not accept query parameters"
        )


def _single_query_params(pairs: list[tuple[str, str]]) -> dict[str, str]:
    params: dict[str, str] = {}
    for key, value in pairs:
        if key in params:
            raise RuntimeError(f"Blocked TossInvest endpoint: duplicate query parameter {key}")
        params[key] = value
    return params


def _is_valid_date(value: str) -> bool:
    year, month, day = (int(part) for part in value.split("-"))
    try:
        date(year, month, day)
    except ValueError:
        return False
    return True


def _is_valid_datetime(value: str) -> bool:
    return _is_valid_date(value.split("T", 1)[0])


def _validation_path(path: str) -> str:
    if not path.startswith("/"):
        raise RuntimeError("Blocked TossInvest endpoint: path must start with /")
    lowered_raw = path.lower()
    if "\\" in path or "%2f" in lowered_raw or "%5c" in lowered_raw:
        raise RuntimeError("Blocked TossInvest endpoint: encoded path separators are not allowed")

    decoded_path = urllib.parse.unquote(path)
    if "\\" in decoded_path:
        raise RuntimeError("Blocked TossInvest endpoint: backslash path separators are not allowed")
    if any(segment in {".", ".."} for segment in decoded_path.split("/")):
        raise RuntimeError("Blocked TossInvest endpoint: dot segments are not allowed")
    return decoded_path


def validate_no_sensitive_keys(value: Any) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            _raise_if_sensitive_key(str(key))
            validate_no_sensitive_keys(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            validate_no_sensitive_keys(child)


def _raise_if_sensitive_key(key: str) -> None:
    normalized = _normalize_payload_key(key)
    if normalized in _DENIED_EXACT_KEYS or any(
        marker in normalized for marker in _DENIED_KEY_MARKERS
    ):
        raise RuntimeError(f"Blocked TossInvest request: sensitive key {key}")


def _normalize_payload_key(key: str) -> str:
    return "".join(char for char in key.lower() if char.isalnum())


def require_int_range(name: str, value: int, *, minimum: int, maximum: int) -> int:
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    if value > maximum:
        raise ValueError(f"{name} must be at most {maximum}")
    return value


def _unicode_escape(codepoint: int) -> str:
    if codepoint <= 0xFFFF:
        return f"\\u{codepoint:04x}"
    codepoint -= 0x10000
    high = 0xD800 + (codepoint >> 10)
    low = 0xDC00 + (codepoint & 0x3FF)
    return f"\\u{high:04x}\\u{low:04x}"


def _text_for_stream(text: str, stream: Any) -> str:
    encoding = getattr(stream, "encoding", None)
    if not encoding:
        return text
    try:
        text.encode(encoding)
        return text
    except LookupError, UnicodeEncodeError:
        pass

    escaped: list[str] = []
    for character in text:
        try:
            character.encode(encoding)
            escaped.append(character)
        except UnicodeEncodeError:
            escaped.append(_unicode_escape(ord(character)))
    return "".join(escaped)


def _write_stream(stream: Any, text: str) -> None:
    stream.write(_text_for_stream(text, stream))


def run_cli(main_func: Any) -> int:
    try:
        return int(main_func())
    except (
        RuntimeError,
        ValueError,
        OSError,
        json.JSONDecodeError,
        urllib.error.URLError,
        socket.timeout,
        TimeoutError,
    ) as exc:
        if os.environ.get("TOSSINVEST_DEBUG"):
            traceback.print_exc()
        else:
            _write_stream(sys.stderr, f"error: {exc}\n")
        return 1


def find_by_code(rows: list[dict[str, Any]], code: str) -> dict[str, Any] | None:
    product_code = normalize_product_code(code)
    for row in rows:
        if row.get("code") == product_code or row.get("productCode") == product_code:
            return row
    return None


def add_price_version_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--price-version",
        choices=("v3", "v4"),
        default="v3",
        help="v3 list (default) or the v4 stock header with localizedCurrency=KRW",
    )


def price_details_path(code: str, version: str) -> str:
    params = {"productCodes": normalize_product_code(code)}
    if version == "v3":
        return build_path("/api/v3/stock-prices/details", params)
    if version == "v4":
        params["localizedCurrency"] = "KRW"
        return build_path("/api/v4/stock-prices/detail", params)
    raise ValueError("price-version must be v3 or v4")


def fetch_price_rows(code: str, version: str) -> list[dict[str, Any]]:
    """Select one price contract. Never retry a failed lookup on another route."""
    result = get_result(price_details_path(code, version))
    if version == "v4":
        if not isinstance(result, dict):
            raise RuntimeError("Unexpected v4 stock price object")
        rows = result.get("prices")
    else:
        rows = result
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise RuntimeError("Unexpected price details response shape")
    if version == "v4" and any(not isinstance(row.get("productCode"), str) for row in rows):
        raise RuntimeError("Unexpected v4 price row without a productCode")
    if version == "v4":
        product_code = normalize_product_code(code)
        return [row for row in rows if row["productCode"] == product_code]
    return rows


def render_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def add_json_format_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format",
        choices=["json"],
        default="json",
        help="Output format; only json is supported",
    )


def render_csv(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return ""
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def emit_output(text: str, output_path: str | None) -> None:
    if output_path:
        Path(output_path).write_text(text, encoding="utf-8")
    else:
        _write_stream(sys.stdout, text if text.endswith("\n") else f"{text}\n")


def _query_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)
