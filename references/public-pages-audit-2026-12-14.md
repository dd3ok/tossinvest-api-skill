# 토스증권 비로그인 웹 점검

한국시간 2026년 12월 13일 밤부터 14일 아침까지 일반 공개 화면을 새 Chromium
컨텍스트에서 열었다. 페이지가 직접 보낸 요청의 경로와 응답 구조, 화면 조작,
별도 Python 요청 결과를 구분했다. 아래 건수는 확인 시점의 표본이다.
[공식 Open API 변경 이력](official-api-audit-2026-12-13.md)은 공개 명세의 비교 기록이다.

## Contents

- [독립 HTTP와 화면 조회](#availability)
- [종목별 탭과 관련 링크](#stock-tabs)
- [시장·산업·검색·스크리너](#market-pages)
- [지수·환율·캘린더](#indices-and-calendar)
- [공개 화면 조회 도구 검증](#page-reader-checks)
- [피드와 커뮤니티](#feed-and-community)

## Availability

[12월 배포 경로 목록](https://www.tossinvest.com/assets/v3/_next/static/d0dPhSQXEusbDHymSA562/_buildManifest.js)의
`sortedPages` 63개를 [9월 분류표](public-pages-audit-2026-09-16.md#complete-route-disposition)와
비교했다. 추가 4개와 삭제 3개는 [11월 변경분](api-catalog.md#november-2026-public-page-check)과
정확히 일치했다. 공개 콘텐츠 유형 16개와 별칭 2개에서 대표 화면을 열었다.
목록에 있는 63개 경로 전부에 접속하거나 로그인 전용 화면을 조사하지 않았다.

**독립 HTTP 13건 모두 400.** 12월 13일 23시 50분부터 14일 0시 3분까지
저장소의 HTTP 전송 함수를 사용했다. 각 표본은 한 번만 요청했으며 쿠키,
인증 헤더, 브라우저 상태를 옮기지 않았다. 원인이 모두 같다고 단정할 수 없다.
현재 화면의 데이터가 필요하면 아래 링크에서 확인하고 화면을 읽은 시각도 쓴다.
로그인 전환, 접근 제한 또는 차단 화면이 보이면 중단한다.

| 표본 | 독립 요청 | 공개 화면에서 확인한 내용 |
| --- | --- | --- |
| 1 | 삼성전자 v2 종목 정보 | 종목명, 코드, 종목별 탭 |
| 2–4 | 삼성전자 최신순 커서, 관련도순 번호, 공시 목록 | 세 목록 모두 다음 묶음으로 이동 |
| 5–6 | 산업 87 뉴스, 투자자별 랭킹 | 산업 뉴스 2쪽, 순매수·순매도 |
| 7–9 | 엔비디아 v4 시세와 주봉, 삼성전자 분기 현금흐름표 | 시세 표시, 주봉 과거 데이터, 재무제표 기간 열 |
| 10–11 | 코스피 기본 정보, USD 환율 3개월 | 지수와 일별 표, 환율 일봉 |
| 12–13 | 12월 월간 캘린더, 공통 스크리너 프리셋 | 월간 이벤트, 11개 공통 프리셋 |

## Stock tabs

| 화면 | 확인 순서와 결과 |
| --- | --- |
| [삼성전자](https://www.tossinvest.com/stocks/A005930) | 차트 · 호가로 이동했다. 종목정보, 뉴스 · 공시, 거래현황, 커뮤니티를 포함해 5개 탭이 보였다. [엔비디아](https://www.tossinvest.com/stocks/NVDA/news)는 거래현황이 없는 4개였다. |
| [차트 · 호가](https://www.tossinvest.com/stocks/A005930/order) | 상단 시세는 v4 상세, 여러 종목의 간략 시세는 v5였다. 삼성전자 1분봉과 SK하이닉스·엔비디아 주봉은 각각 450개 다음에 90개를 요청했다. 엔비디아 일봉·주봉은 앞 응답의 `nextDateTime`이 다음 `from`과 일치했다. 월봉은 336개에서 커서가 끝났다. 주문 패널은 조작하지 않았다. |
| [종목정보](https://www.tossinvest.com/stocks/A005930/analytics) | 주요 정보, 재무, 실적, 배당, 동종 업계 비교, 애널리스트 분석을 확인했다. 재무 → 현금흐름표 옆의 분기 메뉴를 연간으로 바꾸면 `CAS/Q`에서 `CAS/Y`로 바뀌었다. 손익계산서·재무상태표도 확인했다. [SK하이닉스](https://www.tossinvest.com/stocks/A000660/analytics)에서도 영업활동 현금흐름 행을 확인했다. |
| [뉴스](https://www.tossinvest.com/stocks/A005930/news?menu=news) | 최신순 두 묶음은 20건씩, ID 중복 0건이었다. `nextCursor`와 후속 `cursor`가 일치했다. 관련도순은 같은 URL에서 번호 방식으로 전환됐다. 엔비디아 최신순은 17건에도 `hasNext=true`였다. |
| [공시](https://www.tossinvest.com/stocks/A005930/news?menu=disclosure) | 삼성전자 1~3쪽은 각 20건이었다. 엔비디아는 19건 다음에 20건이었다. 삼성전자 KIND 링크를 열자 보고서 상세에 `detail`과 `fieldMap`이 왔다. [뉴스와 공시 식별자](api-stock.md#filings-and-news-apis)를 구분한다. |
| [거래현황](https://www.tossinvest.com/stocks/A010170/transaction-status) | 거래원·투자자 표와 프로그램 매매, 신용거래, 대차거래, 공매도, CFD를 확인했다. CFD는 1건, 50건, 50건이었다. 두 번 모두 `pagingParam.number`와 `key`를 함께 넘겼다. |

## Market pages

| 화면 | 동작과 페이징 |
| --- | --- |
| [홈](https://www.tossinvest.com/) | 실시간 차트에 100종목이 왔다. AI 요약은 같은 수의 종목 코드를 보냈지만 52건만 반환했다. 배열 순서 대신 상품 코드로 연결한다. |
| [투자자별](https://www.tossinvest.com/?ranking-type=domestic_investor_trend&ranking=sell) | 순매도 선택은 `ranking=sell`을 남겼다. 외국인·기관·개인 각각 순매수와 순매도 배열, 기준 시각이 함께 왔다. |
| [지금 뜨는 산업](https://www.tossinvest.com/?ranking-type=trending_category&tics-sort=TRADING_AMOUNT&tics-duration=1m&tics-nation=KR) | 거래대금 → 1개월 → 국내를 선택했다. `1m`은 여기서는 한 달이다. 미국 등락률 96건, 거래대금 100건처럼 정렬·시장별 건수가 달랐다. |
| [해외 산업](https://www.tossinvest.com/sector/87?nation=US) | 주식·관련 ETF의 2쪽은 각각 10행이었다. 뉴스는 13일 4·4건, 14일 재확인 때 5·3건이었다. 3건이 온 2쪽도 `lastPage=false`, 다음 번호는 3이었다. 우측 산업 목록은 별도 서버 페이지 요청 없이 넘어갔다. |
| [국내 산업](https://www.tossinvest.com/sector/79?nation=KR) | 코스닥 비교지수 선택과 ETF 보수비용 오름차순을 확인했다. 레버리지·인버스 제외 결과가 0건으로 바뀌었다. |
| [주식 골라보기](https://www.tossinvest.com/screener) | 기본 결과는 20건에서 끝났다. [저평가 성장주](https://www.tossinvest.com/screener/4)는 스크롤 시 2·3쪽이 연이어 로드됐다. 페이지당 50건이며 화면에 렌더링된 일부 행의 개수와 다르다. |
| 홈 검색 | 전체·종목·산업·뉴스·지수 탭을 확인했다. 반도체 → 산업은 [169](https://www.tossinvest.com/sector/169), SPY → 종목은 [US19930122001](https://www.tossinvest.com/stocks/US19930122001/order), 국고채 → 지수는 국채 지표로 이어졌다. |

## Indices and calendar

- [코스피](https://www.tossinvest.com/indices/KGG01P)에서 두 표의 2번 버튼을
  따로 눌렀다. 일별 순매수는 `nextDate` 날짜를, 일별 시세는 `nextDateTime`
  시각을 각자 `from`에 보냈다. 같은 표의 35행 응답과 다음 요청을 대조했다.
  [코스닥](https://www.tossinvest.com/indices/QGG01P)의 주·월·년은 각 5개 구간이었다.
  [S&P 500](https://www.tossinvest.com/indices/SPX.CBI)의 차트와 일별 시세도 별도였다.
- 지수 우측 채권 탭에서 [한국 국채 3년](https://www.tossinvest.com/indices/KR1BENCH0003?tab=%EC%B1%84%EA%B6%8C)
  지표를 열었다. 기본 3개월 차트는 `kr-s/3m/day:1`로 62행이었다.
  개별 채권의 GUID 링크는 확인하지 못했다.
- [비트코인](https://www.tossinvest.com/indices/VWAP.KRW-BTC)은 1주일 선택 시
  `1w/min:10`, 일별 표 2쪽은 `nextDateTime`을 사용했다.
  [환율](https://www.tossinvest.com/indices/exchange-rate)의 3개월은 `3m/day:1`이었다.
  [웹소켓 확인](websocket-api-reference.md#available-logged-out-page-channels)은 BTC 한 건에 한정했다.
- [캘린더](https://www.tossinvest.com/calendar)는 인접 월을 미리 읽었다.
  경제지표와 해외를 선택하고 [공개 지표 링크](https://www.tossinvest.com/calendar/economic-indicator?date=2026-09-01&ric=USPMI%3DECI)를
  확인했다. 과거 35건, 관련 기사 1건, 예정 지표 2건이 있었고 AI 분석만 비어 있었다.
  종목별 실적이나 경제 일정과 공식 API의 거래일 캘린더는 용도가 다르다.

## Page reader checks

[화면 조회 도구](script-cookbook.md#public-pages)를 임시 설치한 Playwright 1.66.0과 Chromium에서 실행했다.
종목 시세, 뉴스 정렬, 공시, 분기·연간 재무제표, 지수 일별 시세와 순매수, 산업별 주식·ETF·뉴스를 확인했다.

- `stock_chart.py --read-page`로 삼성전자 일봉, SK하이닉스 1분봉·주봉과 엔비디아 1분봉·주봉·월봉에서
  각각 61개를 읽었다. 시각이 최신순이고 중복이 없는지 확인했다. 종가로 다시 계산한 20기간 이동평균과
  볼린저 밴드, 최신 14기간 RSI는 출력값의 소수점 둘째 자리 반올림 범위와 일치했다.
  보조지표는 로컬 계산값이다. 거래소 실시간 데이터와의 일치 여부는 검증하지 않았다.
- `NVDA`가 `US19990122001`로 바뀔 때 공시에서 뉴스로 돌아갔다. 종목 코드가 바뀐 뒤 공시를
  다시 선택했다. 삼성전자·엔비디아의 뉴스와 공시 각 1건, 산업 87의 2쪽 뉴스 1건 등
  링크 5개를 새 창에서 열어 상세 요청의 ID, HTTP 200과 제목을 대조했다.
- 엔비디아 분기 손익계산서의 단위는 백만 USD였다. 국내 종목 표에서 각 칸에 붙은 ‘억’과 구분했다.
- 14일 오전 엔비디아 공시에서 SEC 8-K 한 건을 열었다. 공시 링크의 `reportItem`이
  상세 요청에 `reportItem=1.1.2`로 전달됐고 HTTP 200 응답에 `detail`과 `fieldMap`이 있었다.
  [국내 ETF 공시](https://www.tossinvest.com/stocks/A0162Z0/news?menu=disclosure)는
  상품 코드 `A0162Z0`과 달리 목록과 상세 링크에 회사 코드 `EFKSP0162Z0`을 썼다.
- 코스피 순매수 2쪽과 코스닥 1쪽은 기관 세부 항목 7개를 포함해 총 12열이었다.
  코스피·S&P 500·비트코인 일별 시세 2쪽은 각 7행이었다.
- 산업 87의 주식은 해외, 관련 ETF는 전체가 처음 선택됐다. ETF도 해외로 바꾸고
  각 표 2쪽에서 11위부터 10행씩 확인했다. 관련 뉴스 2쪽은 별도로 3건이었다.

## Feed and community

[뉴스 별칭](https://www.tossinvest.com/news)은 [피드 뉴스](https://www.tossinvest.com/feed/news)로
이동했다. 주요뉴스·최신뉴스·급상승뉴스와 기사 상세를 확인했다.
인기뉴스는 개인화 유형이므로 스크립트에 추가하지 않았다.
[추천 피드](https://www.tossinvest.com/feed/recommended)는 24건 뒤
`lastRecommendId`로 20건이 더 왔다. 추천 피드의 라운지 링크와 홈의
공개 게시물 링크를 따라갔다. 라운지와 [종목 커뮤니티](https://www.tossinvest.com/stocks/US19990122001/community)
인기순은 11건씩 다음 묶음이 왔다. 종목과 연결된 라운지는 서로 다른 커서를 쓴다.
공개 게시물에서 답글 구조를 확인했으나 답글 다음 페이지는 확인하지 않았다.
[출력 정제 규칙](api-community.md#public-community-and-main-page-apis)을 적용한다.

개별 채권, 옵션, 회원 전용 행사, 모든 필터 조합, 인증된 공식 API,
주식·지수의 실시간 이벤트는 이번 검증 범위에 포함하지 않았다.
