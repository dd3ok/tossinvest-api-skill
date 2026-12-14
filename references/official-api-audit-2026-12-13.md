# 토스증권 공식 Open API 변경 내역 점검

2026년 12월 13일 23시 47~48분(한국시간)에 내려받은 공개 자료를
[9월 16일 원본](official-api-audit-2026-09-16.md#source-evidence)과 비교했다.
[개발자 문서](https://developers.tossinvest.com/docs), [문서 색인](https://developers.tossinvest.com/llms.txt),
[공지사항](https://home.tossinvest.com/ko/notice)에서 버전별 기술 변경 이력을 찾지 못했다.
아래 날짜는 확인일이며 각 기능의 출시일은 알 수 없다.
인증, 계좌 조회, 주문, 공식 웹소켓 접속은 실행하지 않았다.

## Contents

- [버전과 규모](#versions)
- [추가된 조회 7개](#new-reads)
- [기존 명세의 변경 사항](#other-changes)
- [문서와 링크 확인](#link-checks)
- [비교 자료와 재현 방법](#evidence)

## Versions

| 비교 항목 | 9월 16일 | 12월 13일 |
| --- | --- | --- |
| [OpenAPI 3.1.0](https://openapi.tossinvest.com/openapi-docs/latest/openapi.json) | 1.2.17 | 1.2.32 |
| 경로 / 메서드와 경로 조합 | 33 / 36 | 40 / 43 (GET 36, POST 6, DELETE 1) |
| 태그 / 스키마 / 공통 응답 | 13 / 90 / 18 | 15 / 109 / 21 |
| [AsyncAPI 3.0.0](https://openapi.tossinvest.com/openapi-docs/latest/asyncapi.json) | 1.2.2 | 1.2.3 |
| 채널 / 작업 | 4 / 10 | 5 / 12 |

기존 REST 경로·작업·스키마 이름과 웹소켓 채널·작업 이름은 모두 남아 있다.
이 비교로 중간 버전별 변경 순서까지 알 수는 없다.

## New reads

새 작업은 모두 GET이다. 인증이 필요한 공식 API와
[비로그인 웹에서 확인한 기능](public-pages-audit-2026-12-14.md)을 구분한다.

| 공식 경로 | 주요 규칙과 웹 화면의 차이 |
| --- | --- |
| [`/api/v1/rankings/investor-trading`](https://developers.tossinvest.com/docs/ranking) | 국내 주식과 ETF의 KRX·NXT 합산 거래액이다. 외국인·기관·개인마다 순매수와 순매도에 `count`를 각각 적용한다. 1~100, 기본 100이며 종목 시세는 없다. 금액은 양수인 원화 정수다. 그룹별 `rankedAt`과 빈 목록을 확인한다. |
| [`/api/v1/sectors`](https://developers.tossinvest.com/docs/sector) | 깊이 0~2의 전체 분류를 한 번에 준다. `parentSectorId`로 상위를 찾는다. 공식 `sectorId`는 이 목록에서 확인한다. 웹 주소의 숫자 TICS ID와의 대응은 검증되지 않았다. |
| `/api/v1/sectors/{sectorId}` | 시장별 6개 기간의 등락률이다. 결측과 0을 구분한다. |
| `/api/v1/sectors/{sectorId}/stocks` | 하위 분류를 포함한 전체 보통주를 시가총액 내림차순으로 준다. 미국도 금액은 원화 기준이다. |
| `/api/v1/sectors/{sectorId}/etfs` | 해당 분류에 직접 속하는 ETF만 직전 분기 시가총액 순으로 나열한다. 종목 기호와 이름만 제공한다. |
| `/api/v1/sectors/rankings` | 깊이 0~1에서 최대 100개다. `type`, `marketCountry`, `duration`이 필수다. 한 달은 공식 `1mo`, 웹 `1m`이다. 공식에는 `6mo`도 있다. 섹터 5개 경로 모두 웹 표의 쪽 번호를 받지 않는다. |
| [`/api/v1/transactions`](https://developers.tossinvest.com/docs/transaction) | 계좌의 결제일 기준 거래내역이다. 미결제는 예상 결제일을 쓴다. `limit` 기본 20, 최대 100이며 짧은 응답도 `hasNext`와 `nextCursor`로 판단한다. 웹 종목의 거래현황 탭과 관련이 없다. |

## Other changes

- 기존 REST 작업 7개가 달라졌다. 조건주문 취소와 수정에 HTTP 409가 추가됐다.
  토큰 발급의 PowerShell 예시, 조건주문 목록·상세와 주문 생성·수정 등
  나머지 5개는 설명 또는 예시가 바뀌었다. 공통 매개변수·헤더·보안 스킴은 그대로다.
- 스키마 19개가 추가됐다. 변경된 기존 스키마 5개 중 `ConditionalOrderCondition`에
  `orderSide`가 필수로 추가됐다(`BUY` 또는 `SELL`). `ConditionalOrderCreateRequest`,
  `ConditionalOrderModifyRequest`, `OAuth2TokenRequest`, `OrderCreateRequest`는
  설명·예시 변경이다. 공통 응답에 `InternalErrorSector`, `InternalErrorTransaction`,
  `SectorNotFound`가 추가됐다.
- [조건주문 이벤트](https://developers.tossinvest.com/docs/conditional-order-event) 채널과
  `subscribeConditionalOrder`, `receiveConditionalOrder`가 추가됐다.
  기존 작업 10개의 정의는 동일하지만 체결·호가·주문 채널의 구독 선언과 연결 설명은 바뀌었다.
  계좌 전용 이벤트를 공개 웹소켓에 추가하지 않는다.
- [개요](https://openapi.tossinvest.com/openapi-docs/overview.md)의 한도 그룹이 18개에서
  21개로 늘었다. 새 `TRANSACTION`, `SECTOR`, `SECTOR_RANKING`은 각 초당 5건이다.
  이 수치는 공개 웹 사용 기준으로 적용할 수 없다. [공식 문서 해석](official-openapi-boundary.md#official-rate-limits)을 참고한다.
- 색인에 [FAQ](https://developers.tossinvest.com/docs/faq)가 추가됐다. 공식 1분봉은
  체결이 없는 분에 국내는 거래량 0, 미국은 봉 생략이 가능하다. 공식 일봉은 거래일의
  현지 자정을 한국 시간으로 표시한다. 집계 대상 차이로 분봉 합과 일봉 거래량이 다를 수 있다.
  공개 차트의 `dt` 의미는 별도로 확인해야 한다.

## Link checks

사이드바의 REST 15개, 웹소켓 5개와 FAQ가 모두 해당 제목으로 열렸다.
9월에 열리지 않았던 [Connection](https://developers.tossinvest.com/docs/connection)도 확인했다.
[Markdown 색인](https://openapi.tossinvest.com/openapi-docs/latest/api-reference/README.md)의
작업 43개는 메서드·경로·작업 ID가 JSON과 일치했다. API 문서 15개에서 해당 위치 43곳을 찾았다.
모델 링크 150개 중 이번에 추가·변경된 스키마와 연결된 23개가 열렸고 명시된 필드 이름도 확인했다.
`OAuth2TokenRequest`는 별도 모델 링크가 없었다. JSON 내부 참조는 REST 439개,
AsyncAPI 24개가 모두 해소됐다. 문서 간 차이는 [여기에 정리했다](official-openapi-boundary.md#document-disagreements).

## Evidence

[비교용 구조와 출처](official-api-structure-2026-12-13.zip)에 공개 자료 6개의 요청·최종 URL,
응답 시각·길이·SHA-256과 REST·AsyncAPI 구조를 보관했다. 원문은 각 출처에서 확인한다.
12월 14일 08시 03분(한국시간)에 같은 URL 6개를 다시 요청했다. 모두 HTTP 200이었고
수신 바이트의 SHA-256이 13일 기록과 일치했다.
`sources.json`의 `sha256`은 수신 바이트, `structureSha256`은 비교용 JSON 바이트 기준이다.
두 구조 파일은 `description`, `summary`, `title`, `example`, `examples`, `x-codeSamples`
키의 값만 `sha256:` 뒤에 16진수 해시를 붙인 문자열로 바꿨다. 해시 입력과 구조 파일 모두
`json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")`
형식이다. 다음 비교 시 같은 방식으로 변환하고, 설명·예시 변경과 실제 구조 변경을 구분한다.
