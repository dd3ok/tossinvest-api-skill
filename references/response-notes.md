# Response Notes

Use this document to interpret returned fields and sanitized output. Request
paths and parameters are maintained in the domain references linked from the
[API catalog](api-catalog.md#choose-a-reference); CLI examples are in the
[cookbook](script-cookbook.md#contents).

Most checked endpoints returned JSON with a top-level `result` key. Do not assume this for every endpoint; verify the response shape before writing client code or documentation.

## Contents

- [Paging By Widget](#paging-by-widget)
- [Stock And Price Shapes](#stock-and-price-shapes)
- [Index And Indicator Shapes](#index-and-indicator-shapes)
- [Analytics Shapes](#analytics-shapes)
- [Filings And News Shapes](#filings-and-news-shapes)
- [Calendar Shapes](#calendar-shapes)
- [Discovery And Screener Shapes](#discovery-and-screener-shapes)
- [Public Community Shapes](#public-community-shapes)
- [Financial POST Shapes](#financial-post-shapes)
- [Transaction Status Shapes](#transaction-status-shapes)
- [Transport And Identifier Checks](#transport-and-identifier-checks-2026-09-07)

## Paging By Widget

Use the continuation that belongs to the same product, tab, filters and sort.
On a sort, period or market change restart the selected widget from its initial state.
Do not derive the next page from the number of displayed or returned rows.

| Widget | Response to use | One follow-up |
| --- | --- | --- |
| Latest company news, cursor variant | `items[]`, `hasNext`, `nextCursor` | `news.py --pagination cursor --cursor` with the exact value |
| Numbered company news and disclosures | `body[]`, `lastPage`, `pagingParam.number` and optional `key` | `--page` and the returned non-null `--key`. Keep size and sort constant. |
| Sector stocks / ETFs | Independent `page`, `size`, `totalCount` | Use `--stock-page` or `--etf-page` for that table only. |
| Sector news | `lastPage` and `pagingParam.number` | `--news-page`. Even a three-row page may continue. |
| Stock candles / index daily quotes | Own `nextDateTime`, including offset | `--from` / `--daily-quote-from`. Pass the original string, encoded once. |
| Index net buying | Daily and range each have `nextDate` | `--net-buying-from` with that widget's date. |
| Stock transaction-status tabs | `pagingParam.number` and returned `key` where present | Keep the selected tab and both continuation inputs, including for CFD. |
| Screener | `lastPage`, `page`, `totalCount` | Send `pagingParam.number` and `size` with the original filters and sort. |
| Recommended feed / comments / replies | `nextLastRecommendId` / `nextLastCommentId` / `nextLastReplyId` and any sort-specific like count | [Sanitized community fields](#public-community-shapes) belong to different lists. |
| Rendered page | Selected tab or page indicator, `readAt`, `renderedCount` or `rows` | Use the matching visible control. A DOM row count cannot determine the server continuation. |

Stop on the requested boundary, a terminal flag, or a missing, malformed or
unchanged required continuation. Report incomplete coverage if the signals
disagree. Do not guess a key or switch a cursor request to a numbered one.
Keep separate the [official pagination rules](official-openapi-boundary.md#stock-reference-and-paging-contracts).

## Stock And Price Shapes

| Endpoint | Observed `result` shape |
|---|---|
| `/api/v1/stock-detail/ui/{productCode}/common` | Object: `name`, `detailName`, `guid`, `symbol`, `marketCode`, `tradingSuspended`, `companyCode`, `badges`, `notices` |
| `/api/v1/stock-infos/header/{productCode}` | Object: `sections[]`; section entries include ranking fields |
| `/api/v2/stock-infos/{productCode}` | Object: `code`, `guid`, `symbol`, `isinCode`, `status`, `name`, `englishName`, `market`, `companyCode`, `companyName` |
| `/api/v2/stock-infos/code-or-symbol/{productCode}` | Same shape as `/api/v2/stock-infos/{productCode}` |
| `/api/v3/stock-prices/details?productCodes={codes}` | List: `code`, `exchange`, `tradeDateTime`, `open`, `high`, `low`, `close`, `volume`, `value`, `base`, `changeType`, `currency` |
| `/api/v4/stock-prices/detail` | Object containing `prices[]` keyed by `productCode`. Keep `marketCurrency`, `close` and localized `closeL` separate. No matching row means an unresolved price. |
| `/api/v3/stock-prices/{productCode}/quotes` | Object: `close`, quote price/volume ladder fields such as `offerPrices`, `offerVolumes`, `bidPrices`, `bidVolumes` |
| `/api/v2/stock-prices/{productCode}/ticks` | List: intraday rows with `time`, `code`, `price`, `base`, `volume`, `tradeType`, `cumulativeVolume` |
| `/api/v2/stock-prices/{productCode}/upper-lower` | Object: `date`, `upperLimit`, `lowerLimit` |
| `/api/v1/c-chart/kr-s/{productCode}/{range}` | Object: `code`, `nextDateTime`, `exchangeRate`, `exchange`, `candles[]`; observed stock ranges include `min:1`, `day:1`, `week:1`, `month:1`; candle entries include OHLCV and amount fields |

No dedicated RSI/MACD/Bollinger response field or endpoint was observed from
`/stocks/A005930/order`. Playwright verification on 2026-04-20 clicked the chart
`+` / `보조지표` button and selected `RSI`; the new requests were icon/font/log
or unrelated dashboard refreshes, not a stock technical-indicator data API. Use
`scripts/stock_chart.py` indicator flags when technical indicators are needed;
they calculate from candle `close` prices and annotate the output with
`source=local-calculation-from-c-chart-candles`.

Do not infer c-chart acceptance from price-details acceptance. On 2026-05-10,
price details accepted `Q520072` and `AMX0221116003`, but c-chart returned HTTP
400 for `us-s/Q520072` and `kr-s/AMX0221116003`. Consumers should validate codes
per endpoint family and record/report skipped incompatible targets separately
from network or payload-shape failures.

Ticker strings are not TossInvest product codes. For US stocks, scripts that accept
display tickers should first resolve `ticker -> TossInvest product/source code`
through a maintained alias table or a verified search/page capture. If the alias is
missing and the raw ticker is sent to price or c-chart endpoints, TossInvest may
return HTTP 400; report this as a product-code resolution failure, not as proof
that TossInvest has no real-time quote/chart path. Keep alias-table details in the
calling application, not in this public skill.

## Index And Indicator Shapes

| Endpoint | Observed `result` shape |
|---|---|
| `/api/v2/index-infos/{indexCode}` | Object: `code`, `name`, `logoImageUrl`, `priceFeedType`, optional trading-window fields such as `tradingStartAt`, `tradingEndAt`, and `isMarketOpen`; commodity responses can include `helperText` and `indexUnitDto` |
| `/api/v1/index-prices/{indexCode}` | Object: `open`, `high`, `low`, `close`, `base`, `changeType`, `high52w`, `low52w`, and related price fields |
| `/api/v1/r-chart/{securitiesType}/{indexCode}/{range}/{step}` | Object: `code`, trading window metadata, and `candles[]`; direct checks returned candles for `KGG01P`, `RFU.GCv1`, `KR1BENCH0010`, `ROB.US10YT-RR`, and `VWAP.KRW-BTC` with `securitiesType=crypto`; current page controls include crypto `1w/min:10`, `1y/week:1`, `5y/month:1` and FX `1y/week:1`, `5y/month:1` |
| `/api/v1/c-chart/{securitiesType}/{indexCode}/day:1` | Object: `code`, `nextDateTime`, `exchangeRate`, optional `exchange`, and `candles[]`; `scripts/indices.py --include-daily-quotes` uses cursor paging via `--daily-quote-from` |
| `/api/v1/crypto-prices?productCodes={codes}` | List: `productCode`, OHLCV fields, `changeType`, `high52w`, `low52w`, `usdPerKrwExchangeRate`, `premium`, `premiumRate` |
| `/api/v1/product/exchange-rate?buyCurrency=USD&sellCurrency=KRW` | Object: `code`, `base`, `close` |
| `wts-cert-api /api/v3/dashboard/wts/overview/indicator/mini-chart` | Object: `indexMap`; public overview mini-chart metadata |
| `wts-cert-api /api/v4/dashboard/wts/overview/indicator` | Current public home indicator aggregate; `scripts/dashboard_ranking.py --kind indicator` uses the exact GET path with no query or body |
| `/api/v3/dashboard/wts/overview/indicator/{indexCode}/related-etfs` | Object: `indexCode`, `etfs[]`; empty POST body accepted in verification |
| `/api/v1/stock-infos/index/net-buying/range` | Object: `code`, `step`, `nextDate`, `investorActivityAmounts[]`; current public page accepts `range=week\|month\|year` |
| `/api/v1/stock-infos/index/net-buying/daily` | Object: `code`, `nextDate`, `investorActivityAmounts[]` |

`scripts/indices.py` has chart presets for these verified r-chart windows:
`intraday=1d/min:5`, `quarter=3m/day:1`, and `daily=1y/day:1`. The script uses
`--securities-type auto` by default: `VWAP.KRW-*` codes infer `crypto`, other
dotted codes such as `RFU.GCv1` and `ROB.US10YT-RR` infer `us-s`, and non-dotted
codes such as `KGG01P` and `KR1BENCH0010` infer `kr-s`. Preserve the original
case for dotted indicator codes.

## Analytics Shapes

| Endpoint | Observed `result` shape |
|---|---|
| `/api/v1/companies/{companyCode}/sales-compositions` | Object: `code`, `fiscalYear`, `endDate`, `compositions[]`, `dataSource`; compositions include `business`, `product`, `ratio` |
| `/api/v2/companies/{companyCode}/tics` | Object: `baseDate`, `majorList[]`, `minorList[]`; list entries include `id`, `title`, `imageUrl`, `representative`, `companyCount`, `rankings` |
| `/api/v2/stock-infos/{productCode}/overview` | Object: `type`, `market`, `company`, `marketValueKrw`, `marketValue`, `enterpriseValueKrw`, `enterpriseValue`, `dataSource`, `listDate`, `etp`, `etf`, `etn` |
| `/api/v2/stock-infos/consensus/{productCode}` | Object: `targetPrice`, `pointDate`, `pastClosePrices[]` |
| `/api/v1/stock-detail/ui/wts/{productCode}/analyst-opinion` | Object: opinion counts, `targetPrice`, `description` |
| `/api/v1/stock-detail/ui/wts/{productCode}/analyst-reports` | Object: `analystReportGroups[]` |
| `/api/v1/stock-detail/ui/wts/{productCode}/investment-indicators` | Object: `indicatorSections[]` |
| `/api/v1/stock-infos/dividend/{productCode}/summary` | List: `exDate`, `paymentDate`, `currency`, `ratio`, `cash`, `cashKrw`, `yieldRatio`, `ttmYieldRatio` |

## Filings And News Shapes

| Endpoint | Observed `result` shape |
|---|---|
| `/api/v1/stock-detail/companies/{companyCode}/filings` | Object: `pagingParam`, `body[]`, `lastPage` |
| `/api/v2/news/companies/{companyCode}` | Object: `pagingParam`, `body[]`, `lastPage` |
| `/api/v2/news/companies/{companyCode}/cursor` | `items[]`, `hasNext`, `nextCursor` for latest news |
| `/api/v1/stock-infos/filings/companies/{companyCode}/report/{reportId}` | The observed KIND detail included `detail` and `fieldMap` |
| `/api/v2/news/{newsId}` | News detail object; verify exact keys per current response before transforming |

Company identifiers come from `stockInfo.companyCode`, rather than a product-code
prefix rule. The news/filings CLIs perform a metadata lookup unless supplied with
an already observed `--company-code`. Checked mappings on 2026-09-16 included
`US19990122001` → `NAS00208X-E0` and `A0162Z0` → `EFKSP0162Z0`; the associated
news and filings requests each returned two rows. Their output `companyCode` is
the resolved identifier; missing metadata causes an error without a guessed request.

For the numbered company-news endpoint, continue with the returned `pagingParam.number` and optional
`pagingParam.key`, preserving code/size/order. `news.py --key` accepts the opaque
key without interpreting its contents; omit it when null. The 2026-09-16
`A005930` latest-news check returned two disjoint two-row pages with null keys.
Its row keys included `id`, `createdAt`, `updatedAt`, `source`, `title`, `summary`,
`contentText`, `stockCodes`, `stockInfo`, `ticsIds`, `ticsTitles`, `relatedNews`,
`newsType`, `imageUrls`, and `resolvedNewsMetaLabels`.

Latest news also used the [cursor endpoint](api-stock.md#filings-and-news-apis).
Its CLI JSON has `news.items[]` and `news.hasNext`. For CSV, both contracts
emit just rows. Retain JSON for continuation information. On December 14 an
NVIDIA list returned 17 rows and still had a next cursor. A numbered latest
request was observed too. The selected order alone cannot identify the pager.

A filing detail is separate from the list. `filings.py --report-id` returns
`companyCode`, `reportId`, `reportItem` and the response under `detail`.
The observed KIND report had `detail` and `fieldMap` inside that object.
Public overlay links include only validated article or report identifiers.

## Calendar Shapes

| Endpoint | Observed `result` shape |
|---|---|
| `wts-cert-api /api/v4/calendar/monthly/{YYYY-MM}` | Object: `events[]`, `includeMajorStock`; monthly page filters are applied client-side by `calendar.py` |
| `wts-cert-api /api/v4/calendar/monthly/{YYYY-MM}/index?countryType=kr\|us` | Object: `events[]`, `includeMajorStock`; public index-page calendar subset |
| `wts-cert-api /api/v1/calendar/economic-indicators/{ric}` | Object: `category`, `frequency`, `name`, `announcementDate`, `announcementTime`, `indicatorDetail`, `historicalData[]`, `relatedNews`, `relatedArticles[]`, `upcomingIndicators`, `upcomingLive` |
| `wts-cert-api /api/v1/nova-calendar/ai/analysis/indicators` | Object: `title`, `contents`, `cacheCreatedAt`. A null result means no AI analysis. Keep the indicator detail and history. |

## Discovery And Screener Shapes

| Endpoint | Observed `result` shape |
|---|---|
| `/api/v3/search-all/wts-auto-complete` | List of typed sections. Each row has `type` and `data`; `data.items[]` contains public products, news, industries, screeners, or market indices. Stock labels include `keyword`/`productName`; industry labels use `title` (live-checked 2026-09-16). `scripts/market_search.py` preserves these labels and bounded `subSectionQuery`, limits rows locally, and supports four typed related-panel queries through `--related-kind`. |
| `/api/v2/dashboard/wts/overview/tics/ranking` | Object: `basedAt`, `duration`, `tics[]`; rows include `ticsId`, `name`, `rank`, `fluctuationRate`, market-cap/trading-amount totals, and leading stock. |
| `/api/v2/dashboard/wts/overview/tics/{ticsId}/stocks` | Object: `nation`, `page`, `size`, `sortBy`, `sortOrder`, `totalCount`, `stocks[]`; rows include price, change, market cap, trading value, volume, analyst opinion, and signal. |
| `/api/v2/dashboard/wts/overview/tics/{ticsId}/etfs` | Object: paging/sort metadata plus `etfs[]`; rows include price, change, trading value, expense ratio, leverage factor, and top holding. |
| `wts-cert-api /api/v1/screener/filters/base` | Object with `basedAt`; `scripts/screener_count.py --include-filter-base` uses exact `{filterId, nation}` bodies for selected allowlisted filters. |
| `wts-cert-api /api/v1/screener/filters/range` | Object with current `min` and `max`; `--include-filter-range` accepts only filters already validated by the script. |

Related search results checked on 2026-09-16 share `data.items[]` and an empty
`data.subSections` in the sampled responses. `RELATED_TOPIC` includes a section
title; `COMPANY_TICS` includes section `id`/`title`; stock items expose
`productCode`, `productName`, optional `companyName`/`code`, and currency maps
`base`/`close` with `krw`/`usd` values. `MARKET_INDEX_DESCRIPTION` items contain
`code` and `description`. The script allows only those fields and records raw
received count versus locally emitted count. `truncated` means the output limit
cut the returned array; it is not a `hasNext` cursor or server page indicator.
See the [typed related-search options](api-market.md#dashboard-and-discovery-apis).

| Endpoint | Observed `result` shape |
|---|---|
| `/api/v1/tics/all` | Object: `baseDateTime`, `ticsItems[]` |
| `/api/v1/rankings/contents/tics_margin_depth1/tags/{tag}` | Object: ranking metadata such as `rankingId`, `info`, `type`, and ranking rows |
| `/api/v2/news/tics/{ticsId}` | Object: `pagingParam`, `body[]`, `lastPage` |
| `POST /api/v2/dashboard/wts/overview/tics/ranking` | Object: `basedAt`, `duration`, `tics[]`; rows include `rank`, `ticsId`, `name`, `fluctuationRate`, KRW/USD trading amount and market cap, `stockCount`, `leadingStock` |
| `/api/v2/dashboard/wts/overview/tics/{ticsId}/overview` | Object: `ticsId`, `name`, `description`, `summary`, `companyCount`, `etfCount`, `depth`, `relatedTics[]` |
| `/api/v2/dashboard/wts/overview/tics/{ticsId}/simple` | Object: `ticsId`, `name`, `summary`, `imageUrl`, `duration`, `changeRate` |
| `/api/v1/dashboard/wts/overview/tics/{ticsId}/comparison-chart` | Object: `baseDate`, `indicators[]`; indicator rows include identity fields plus `prices` and `fluctuationRates` arrays |
| `POST /api/v2/dashboard/wts/overview/tics/{ticsId}/stocks` | Object: `ticsId`, `nation`, `page`, `size=10`, `totalCount`, `sortBy`, `sortOrder`, `stocks[]`; rows include price, change, market cap, trading value, volume, analyst opinion, and public UI signal fields |
| `POST /api/v2/dashboard/wts/overview/tics/{ticsId}/etfs` | Object: `ticsId`, `nation`, `page`, `size=10`, `totalCount`, `sortBy`, `sortOrder`, `includeLeverageInverse`, `etfs[]`; rows include price, change, trading value, expense ratio, leverage factor, and top holding |
| `/api/v2/dashboard/wts/overview/tics/{ticsId}/news?number={page}` | Object: `body[]`, `lastPage`, next `pagingParam`, `totalCount`; reported size 5, actual length can be shorter even with `lastPage=false` |
| `wts-cert-api /api/v1/screener/screen/count` | Number count for body `{ "filters": [], "nation": "kr" }` or `"us"`; also accepted `RSI_범위`, selected price-condition filters, and selected technical-analysis `conditions[]` filters in verification |
| `wts-cert-api /api/v2/screener/screen` | Object: `totalCount`, `page`, `lastPage`, `stocks[]`, `columns[]`; body requires `pagingParam.size` in addition to `filters[]` and `nation`; `pagingParam.number` worked for page selection; observed `sort` shape uses `column`, `label`, `order` |
| `POST /api/v1/dashboard/wts/overview/ai-signals` | `signals[]` with `productCode`, `reasoningDescription`. Match by product code. Missing rows do not imply a neutral opinion. |
| `/api/v1/dashboard/wts/overview/signals?codes={codes}` | Legacy GET with `stockCode` and `signals[]` |

The checked RSI screen uses filter id `RSI_범위` with condition id
`NUMBER_RANGE_DEFAULT` and type `NUMBER_RANGE`. Oversold-style requests use
`to: 30` with `includeTo: true`; overbought-style requests use `from: 70` with
`includeFrom: true`.

The checked technical screens use these type strings: `PRICE_MOVING_AVERAGE_CROSS_ARRAY`,
`MOVING_AVERAGE_CROSS_ARRAY`, `MOVING_AVERAGE_ALIGN_ARRAY`, and
`PRICE_BOLLINGER_BAND_CROSS_ARRAY`. Direct checks on 2026-04-20 accepted
`conditions[]` bodies for price moving-average cross, moving-average cross,
volume moving-average cross, moving-average alignment, and Bollinger Band cross.

For sorting, guessed shapes such as `{id, order}` returned HTTP 400. A Playwright
capture of the screener page showed the working shape
`{"column":"C_시가총액","label":"시가총액","order":"DESC"}`. Direct checks accepted
that shape for market capitalization, volume, analyst-rating, and the current
preset-specific `C_주가등락률_1W` price-change column.

Direct checks on 2026-04-20 also accepted price-condition filters for 5-day
price change up/down, 20-day price change up, 5-day consecutive rise/fall,
52-week high within 20 days, and 52-week low within 20 days. These use the same
`conditions[]` wrapper as the technical presets.

## Public Community Shapes

Rechecked 2026-09-07: stock comment `subjectId` is the stock metadata **`guid`**,
not its `code`. The current browser caller passes that GUID. Resolve all stock
inputs through `/api/v2/stock-infos/code-or-symbol/{input}` before the comment
request; for example, `A005930` resolves to `KR7005930003`. The CLI's output
`subjectId` is the actual GUID, so consumers must not interpret it as a product
code. Missing or malformed GUID metadata is an error, with no product-code fallback.

Comment and post-reply pagination rejects missing continuation IDs, repeated
cursors, and cycles before issuing another request or returning an unusable
continuation. When a local row limit cuts a page short, continue from the last
emitted row's ID. If that row lacks an ID, fail instead of reusing an earlier ID.
These checks preserve the existing 1–5 page and 100-row client caps.

| Endpoint | Observed `result` shape |
|---|---|
| `wts-cert-api /api/v4/comments` | Object: `results[]`, `hasNext`, `key`, `totalCount`; use `lastCommentId={key}` for the next page |
| `wts-cert-api /api/v2/comments/{commentId}/replies` | Object: `results[]`, `hasNext`, `key`, `totalCount`; continue with `lastCommentId=key` and the last raw row's `statistic.likeCount` as `lastLikeCount`, preserving `replySortType=POPULAR\|NEWEST\|OLDEST` |
| `wts-cert-api /api/v1/comments/{postId}/replies` | Object: `topic`, `comment`, `replies`; `replies.body[]` is continued with the numeric `lastReplyId` cursor |
| `wts-cert-api /api/v4/feed/recommend/ranking-posts` | Object: `feeds[]`, `key.lastRecommendId`; source rows include profile/social fields, so `feed.py` emits sanitized comments and normalized `nextLastRecommendId` only. Continuation requires a nonempty raw page and a valid key; zero sanitized comments alone does not end pagination. |
| `wts-cert-api /api/v1/boards/STOCK/{productCode}/related` | Object: `about`, `commentCount`, `followingCount`, `isMember`, `logoImageUrl`, `subjectId`, `title` |
| `wts-cert-api /api/v1/community/board/{productCode}/recommend-profiles` | List of profile suggestions; sanitize before displaying |
| `wts-cert-api /api/v1/community/top-rankings/{ranking}` | Object: `type`, `items[]`; `scripts/feed.py --kind community-ranking` emits at most 10 rows and removes profile ids, avatar URLs, and follow/personal flags |

Raw comment rows include public profile and interaction fields such as
`authorUserProfileId`, `author.userProfileId`, `profilePictureUrl`,
`shortDescription`, `statistic.followerCount`, `isFollowing`, `isBookmarked`,
and `isMyProfile`. Do not return raw rows from user-facing scripts.

`scripts/community_comments.py` supports `subjectType=STOCK`, bounded
`subjectType=LOUNGE` reads, and public post permalinks. It emits sanitized rows with fields such as
`commentId`, `type`, `authorNickname`, `message`, `board`, `statistic`,
`holding`, `createdAt`, `updatedAt`, and optional media summary. The sanitizer
removes profile ids, profile/avatar URLs, follow/bookmark flags, follower counts,
and replaces obvious phone, email, and long-number strings with tokens such as
`redacted-phone`. Permalink output adds bounded `replies[]`, `hasNext`, and
`nextLastReplyId`; feed output applies the same sanitizer boundary before
emitting `feeds[]`. Numeric profile ids embedded in mention markup are removed,
and a prior normalized cursor can be supplied with `--last-comment-id` or
`--last-reply-id`.

The 2026-09-16 logged-out `A005930/community` reply check returned two sanitized
rows for the expanded public comment: `hasNext=false`, a numeric `key`, and
`totalCount=null`. No second page was requested. The sorted v2 continuation
contract is verified in deployed source, while this direct response verifies
only the first page with `replySortType=POPULAR`.

`community_comments.py --comment-id` emits a bounded v2 reply envelope with
`replySort`, `lastCommentId`, `lastLikeCount`, `pagesFetched`, `hasNext`,
`nextLastCommentId`, `nextLastLikeCount`, `totalCount`, and sanitized `replies`.
Use `--reply-sort popular|newest|oldest` and the paired
`--reply-last-comment-id`/`--reply-last-like-count` to resume; zero likes is a
valid cursor value. The existing `--pages`/`--limit` bounds apply. Duplicate
reply IDs are emitted once; missing, malformed, repeated, or cyclic continuation
IDs fail explicitly. Local truncation resumes from the last emitted reply's ID
and like count so unreturned rows are not skipped. An ended page clears both
next-cursor fields even if the server retains a key.

`--include-replies` retains each comment's sanitized `replies` list and adds
`replyPagination` metadata for a single bounded reply page. Resume an individual
comment through `--comment-id`; the legacy Python `fetch_comment_replies()`
helper still returns only the sanitized list. V1 post `lastReplyId` and v2
sorted reply cursors remain separate contracts.

## Financial POST Shapes

Statement selectors checked again on 2026-12-14 use
`{factorCode:"INC"|"BAL"|"CAS",period:"Q"|"Y"}` for
`/financial-statement-records`. `INC`, `BAL`, and `CAS` mean income statement,
balance sheet, and cash-flow statement. Four direct `A005930` checks in September confirmed
all three quarterly statements and annual cash flow: response
`selectedFactor.code`/`selectedPeriod.code` matched the request and `table`
contained ten `{period,value[]}` entries. This table is not a paged list.

`financials.py --kind records --statement cash-flow --period year` supplies
this verified body without custom-body opt-in. Named selectors reject other
kinds and any simultaneous body file; omitting both selectors preserves `{}`.

Comprehensive uses separate indicator codes: the same sample defaulted to
`{factorCode:"LIABILITY_RATIO",period:"Q",range:3}` and offered liability,
current, and interest-coverage ratios. Read factor/period/range codes from
`selectable*` before non-default requests. Do not interpret comprehensive as
the income/balance/cash-flow tab selector. Full contracts and direct-check
limits are in [Analytics APIs](api-stock.md#analytics-apis).

The checked analytics POST endpoints accepted `Content-Type: application/json` with `{}` during manual verification:

```text
POST /api/v2/companies/{productCode}/financial-statements/comprehensive
POST /api/v2/companies/{productCode}/financial-statement-records
POST /api/v2/companies/{productCode}/financial/estimate/revenue
POST /api/v2/companies/{productCode}/financial/estimate/eps
POST /api/v2/companies/{productCode}/financial/estimate/operating-income
POST /api/v2/stock-infos/evaluation/{productCode}
POST /api/v2/stock-infos/evaluation-comparison/{productCode}
POST /api/v2/stock-infos/stability/{productCode}
POST /api/v2/stock-infos/revenue-and-net-profit/{productCode}
POST /api/v2/stock-infos/operating-income/{productCode}
```

Observed result keys:

| Endpoint family | Observed `result` keys |
|---|---|
| `/financial-statements/comprehensive` | `selectedFactor`, `selectableFactors`, `selectedRange`, `selectableRanges`, `selectedPeriod`, `selectablePeriods`, `graph`, `table` |
| `/financial-statement-records` | `selectedFactor`, `selectableFactors`, `selectedPeriod`, `selectablePeriods`, `isKr`, `table` |
| `/financial/estimate/revenue` | `selectedRange`, `selectableRanges`, `selectedPeriod`, `selectablePeriods`, `revenueEst`, `revenueEstKrw`, `revenueEstJpy`, `fluctuation`, `fluctuationKrw`, `fluctuationRate`, `position`, `graphs`, `tables` |
| `/financial/estimate/eps` | `selectedRange`, `selectableRanges`, `selectedPeriod`, `selectablePeriods`, `epsEst`, `epsEstKrw`, `epsEstJpy`, `fluctuation`, `fluctuationKrw`, `fluctuationRate`, `position`, `graphs`, `tables` |
| `/financial/estimate/operating-income` | `selectedRange`, `selectableRanges`, `selectedPeriod`, `selectablePeriods`, `operatingIncomeEst`, `operatingIncomeEstKrw`, `operatingIncomeEstJpy`, `fluctuation`, `fluctuationKrw`, `fluctuationRate`, `position`, `graphs`, `tables` |
| `/evaluation` | `per`, `pbr`, `psr`, `median`, `position` |
| `/evaluation-comparison` | `selectedFactor`, `selectableFactors`, `selectableFactorsList`, `selectedTics`, `selectableTics`, `selectedRange`, `selectableRanges`, `selectedPeriod`, `selectablePeriods`, `graphType`, `stockGraphs`, `stockTables`, `ticsStocks`, `median`, `position`, `ttmValue` |
| `/stability` | `liabilityRatio`, `currentRatio`, `interestCoverageRatio`, `median`, `position` |
| `/revenue-and-net-profit` | `companyName`, `selectedRange`, `selectableRanges`, `selectedPeriod`, `selectablePeriods`, `recentFiscalYear`, `recentFiscalQuarter`, `recentNetProfit`, `recentNetProfitKrw`, `recentNetProfitJpy`, `fluctuationRate`, `position`, `graph`, `table` |
| `/operating-income` | `companyName`, `selectedRange`, `selectableRanges`, `selectedPeriod`, `selectablePeriods`, `recentFiscalYear`, `recentFiscalQuarter`, `recentOperatingIncome`, `recentOperatingIncomeKrw`, `recentOperatingIncomeJpy`, `fluctuationRate`, `position`, `graph`, `table` |

## Transaction Status Shapes

On December 14, CFD returned 1, 50 and 50 rows for `A010170`. Both follow-ups
used the preceding number and key. Keep the tab and selectors unchanged.
See [the current check](public-pages-audit-2026-12-14.md#stock-tabs).

The September 16 baseline on the public `A010170` transaction-status page used UI
observation, deployed source, and direct GET responses; this was not a browser
network capture. Source links and exact UI field mappings are in the
[transaction-status audit](transaction-status-audit-2026-09-16.md).

| Endpoint | Observed `result` shape |
|---|---|
| `/api/v1/mds/broker/trading-ranking?code={productCode}` | Object: `code`, `top5ActivityList[]`, foreign ask/bid volume and value fields, `updatedAt` |
| `/api/v1/stock-infos/trade/trend/trading-trend` | Object: `pagingParam`, `body[]`, `lastPage`; body entries include investor buy/sell/net volume fields. Live KR rows include aggregate net fields for individual/foreigner/institution total/other corporation plus institution-detail fields: `netFinancialInvestmentBuyVolume`, `netInsuranceBuyVolume`, `netOtherFinancialInstitutionsBuyVolume`, `netTrustBuyVolume`, `netPrivateEquityFundBuyVolume`, `netPensionFundBuyVolume`, `netBankBuyVolume`. Some detail categories expose gross buy fields but not matching sell fields; use explicit `net*BuyVolume` fields for net-flow semantics. |
| `/api/v1/stock-infos/trade/trend/program-trading` | Object: `pagingParam`, `body[]`, `lastPage`; body entries include arbitrage, non-arbitrage, and total buy/sell/net quantities plus `arbitrageNetBuyChangeQuantity`, `nonArbitrageNetBuyChangeQuantity`, `totalNetBuyChangeQuantity` |
| `/api/v1/stock-infos/trade/trend/fixed-trading-trend` | List: date-bounded investor buy/sell/net volume rows. Live KR rows include `netIndividualsBuyVolume` (개인), `netForeignerBuyVolume` (외국인), `netInstitutionBuyVolume` (기관계), `netOtherCorporationBuyVolume` (기타법인), and institution-detail net fields such as `netFinancialInvestmentBuyVolume`, `netInsuranceBuyVolume`, `netOtherFinancialInstitutionsBuyVolume`, `netTrustBuyVolume`, `netPrivateEquityFundBuyVolume`, `netPensionFundBuyVolume`, `netBankBuyVolume`. |
| `/api/v1/stock-infos/trade/trend/accumulated-fixed-trading-trend` | List: date-bounded accumulated net investor-volume rows |
| `/api/v1/stock-infos/trade/trend/accumulated-fixed-trading-trend/detail` | Object: accumulated net investor-volume fields by detail category |
| `/api/v1/mds/info/margin-loan` and `/api/v1/mds/info/securities-landing` | Object: `pagingParam`, `body[]`, `lastPage`; current credit UI rows use `increaseDecreaseQuantity`, `newQuantity`, `returnQuantity`, `balanceQuantity`, `balanceRate`, `lendingRate`; also observed `baseDate`, `close`, `fluctuationRate`, `updatedAt` |
| `/api/v1/mds/info/credit` | Older combined object: `pagingParam`, `body[]`, `lastPage`; rows include margin loan and securities lending balance/rate fields, but omit current UI new/returned quantity and lending-rate detail |
| `/api/v1/mds/info/lending-trading` | Object: `pagingParam`, `body[]`, `lastPage`; UI uses `lendingTradingFluctuation` for change, then `executionQuantity`, `repaymentQuantity`, `lendingTradingBalanceVolume`, `lendingTradingBalanceAmount` |
| `/api/v1/mds/info/short-selling-trend` | Object: `pagingParam`, `body[]`, `lastPage`; rows include `shortTradingVolume`, `shortTradingAmount`, `shortSellingTradingAmountRatio`, `shortSellingAveragePrice` |
| `/api/v1/mds/info/cfd` | Object: `pagingParam`, `body[]`, `lastPage`; rows include new/settle/balance buy and sell quantity/rate fields |

For recent investor/program and all six supported MDS page types, continue with the returned
`pagingParam.number` and `pagingParam.key`; `trading_trend.py --page/--key`
preserves those applied inputs in its output.

`--normalize-investors` preserves raw `result` and adds category rows containing
the existing `date`, `investorType`, `labelKo`, `field`, and `netBuyVolume`, plus:

- `hasData`: the relevant availability flag, or null when the flag is absent;
  false when the value is null or the category is only available as an intraday
  group. Explicitly unavailable categories have `netBuyVolume=null`. Missing
  flags preserve the previous numeric output with unknown availability.
- `hasIndividual`, `hasForeigner`, `hasInstitution`, `inMarketTime`, `updatedAt`:
  source metadata, with null for absent fields. The UI gates institution detail
  (including pension, bank, and other corporation) on `hasInstitution`; this is
  an observed display rule, not a separate per-category publication guarantee.
- `dataGrouping`: `category` normally, or `intraday-group` for the five grouped
  constituent categories while `inMarketTime=true`. Grouped rows include
  `groupField`, and their individual `netBuyVolume` is null.

The additional `normalizedInvestorGroups` list keeps intraday group values
separate from category net volumes. Each record includes `date`, `labelKo`,
`investorTypes`, `sourceField`, `value`, `valueKind`, `hasData`, `inMarketTime`,
`updatedAt`, and availability flags. `netInsuranceOtherBuyVolume` combines
financial investment/insurance/other financial and has `valueKind=net`.
`trustAndPrivateEquityFundBuyVolume` combines trust/private equity and has
`valueKind=unspecified`: its exact UI source field is known, but its gross/net
semantics are not established. Missing group fields produce no synthetic group
record. After-hours category rows retain their own net fields and the group list
is empty.

On 2026-09-07, the credit endpoint with `size=3` returned two rows on page 1
and `lastPage=false` with a cursor; page 2 returned three rows with no date
overlap. A short page alone is not an end condition. Follow server continuation
metadata, preserve the stock/size/filter state, and stop on a repeated cursor.

The 2026-09-16 `A010170` CFD check returned `body=[]` for `size=3` while
`lastPage=false`. The deployed client's initial `size=50` returned 25 historical
rows. An empty first page does not establish an empty series; retain bounded
cursor continuation and deduplicate dates when combining pages.

The 2026-09-16 A005930 short-selling sample also returned two rows for `size=3`
with `lastPage=false` and a continuation. Additional row fields included
`shortSellingRatio`, `volume`, `tradingAmount`, `inMarketTime`, and `updatedAt`.
Preserve web ratio fields as returned: the official API's decimal-fraction
definitions for `shortSellingVolumeRate` and `shortSellingAmountRate` do not
establish the units of these differently named web fields. The
[targeted impact check](official-api-audit-2026-09-16.md#public-client-impact)
records the sample scope.

The subsequent `A010170` UI/source check verified that `foreignerRatio`, current
credit `balanceRate`/`lendingRate`, CFD balance rates, and short-selling
`shortSellingTradingAmountRatio` are percentage points: the UI divides by 100
before percent formatting, so raw `1.85` displays as `1.85%`. Quantity fields
are displayed as shares and amounts as KRW, sometimes abbreviated. The
short-selling average comes from `shortSellingAveragePrice`, rounded down to
integer KRW. `shortSellingRatio` is a separate field; it was `0.544` when the
amount-ratio field was `0.54` on 2026-09-14.

Recent and fixed-date investor results retain distinct provenance: `A010170`
foreign net volume on 2026-09-15 was `103327` in the recent response/UI table
versus `97744` in fixed-date data. The page mentions off-market transactions,
but the discrepancy's cause was not proven. Do not silently substitute one
series for the other.

## Transport And Identifier Checks — 2026-09-07

The shared HTTP client accepts an approved HTTPS origin only, rejects redirects,
reads at most 16 MiB plus one detection byte, and requires an object JSON envelope;
`get_result` also requires a `result` key. The 16 MiB bound is a local client limit. HTTP errors include
the status and validated method/path; their response body and exception cause are
not printed, including in debug mode, and the error response is closed.

Index news and AI-detail builders preserve dotted index identifier case such as
`RFU.GCv1`, using the same normalization as `indices.py`. This is identifier
correctness, not evidence of anonymous access to a login-gated indicator or AI
detail. Stock-code normalization remains separate.

The current metadata sample also includes `singleStockEtp`,
`optionOvertimeSupported`, and `nxtOpenDateRecent`. These are observed response
fields, not newly guaranteed required fields or authorization for option trading.
