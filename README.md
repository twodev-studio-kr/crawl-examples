# crawl-examples

웹 데이터 수집에서 자주 만나는 일곱 가지 상황을 각각 실행 가능한 예제로 정리했습니다. 모두 크롤링 연습용으로 공개된 사이트(toscrape.com, scrapethissite.com)를 대상으로 하고, 결과를 엑셀과 CSV로 저장합니다.

[![ci](https://github.com/twodev-studio-kr/crawl-examples/actions/workflows/ci.yml/badge.svg)](https://github.com/twodev-studio-kr/crawl-examples/actions/workflows/ci.yml)

## 예제

| 예제 | 상황 | 푸는 방법 | 실제 실행 결과 |
|---|---|---|---|
| [`catalog`](examples/catalog/collect.py) | 목록 50페이지와 상세 1,000페이지를 전부 수집 | 작업자 6개가 요청 간격 제한을 함께 쓰며 병렬 수집, 상품 코드로 중복 검사 | 상품 1,000건, 요청 1,050회, 실패 0, 71초 |
| [`login_dynamic`](examples/login_dynamic/collect.py) | 로그인해야 하고 자바스크립트로 그려지는 페이지 | 브라우저(Playwright)로 로그인, 렌더링 대기, 다음 버튼 클릭 | 100건, 21초 |
| [`json_api`](examples/json_api/collect.py) | 스크롤하면 더 불러오는 무한 스크롤 | 화면이 호출하는 JSON API를 직접 호출하고 `has_next` 가 끝날 때까지 반복 | 100건, 요청 10회, 3초 |
| [`viewstate_form`](examples/viewstate_form/collect.py) | 앞 선택에 따라 뒤 선택지가 바뀌는 검색 폼, 숨은 값(`__VIEWSTATE`) 필요 | 응답마다 숨은 값을 읽어 다음 요청에 실어 보내는 연쇄 요청 | 232건, 요청 270회, 82초 |
| [`paginated_table`](examples/paginated_table/collect.py) | 여러 페이지에 걸친 표 | 페이지 크기를 키워 요청 수를 줄이고, 행 수가 모자란 페이지에서 종료 | 582행, 요청 6회, 4초 |
| [`ajax_endpoint`](examples/ajax_endpoint/collect.py) | 클릭해야 내용이 채워지는 화면 | 화면에서 선택지를 읽고, 화면이 부르는 주소를 직접 요청 | 87건, 요청 7회, 4초 |
| [`change_monitor`](examples/change_monitor/monitor.py) | 매일 수집하고 바뀐 것만 알고 싶음 | 실행마다 SQLite에 기록을 남기고 직전 기록과 비교해 신규, 삭제, 가격, 재고 변경만 출력 | 100건 비교, 요청 5회, 3초 |

실행 결과는 2026-12-30에 직접 실행한 값이고, 기록과 결과 앞부분은 [`samples/`](samples) 에 있습니다. 브라우저가 필요한 것은 `login_dynamic` 하나뿐입니다. 나머지는 화면이 실제로 주고받는 요청을 찾아 그대로 보내는 방식이라 빠르고 가볍습니다.

## 실행

Python 3.10 이상이 필요합니다.

```bash
git clone https://github.com/twodev-studio-kr/crawl-examples.git
cd crawl-examples
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m examples.json_api.collect
python -m examples.catalog.collect --max-pages 2      # 전체는 옵션 없이, 약 1분
python -m examples.viewstate_form.collect --max-authors 5
python -m examples.paginated_table.collect
python -m examples.ajax_endpoint.collect
python -m examples.login_dynamic.collect --show       # Chrome 이 설치돼 있어야 합니다
```

결과는 각 예제 폴더의 `out/` 에 생깁니다.

변경 감지는 두 번 이상 실행해야 비교가 됩니다. 연습용 사이트는 내용이 바뀌지 않으므로, `--demo-change` 로 직전 기록을 일부 바꿔 알림이 어떻게 나오는지 볼 수 있습니다.

```bash
python -m examples.change_monitor.monitor                # 첫 실행: 기록만 저장
python -m examples.change_monitor.monitor                # 변경 0건
python -m examples.change_monitor.monitor --demo-change  # 변경 3건
```

```
직전 기록 3건을 바꿔 둠 (가격 1건, 재고 1건, 삭제 1건) - 알림 예시용
수집: 목록 5페이지, 상품 100개
기록 #2 과 비교: 변경 3건
    [신규] America's Cradle of Quarterbacks: ... £22.50
    [가격] A Light in the Attic £56.77 → £51.77 (-5.00)
    [재고] Aladdin and His Wonderful Lamp 품절 → 입고
```

정기 실행은 cron 한 줄이면 됩니다.

```
0 8 * * * cd /path/to/crawl-examples && .venv/bin/python -m examples.change_monitor.monitor
```

## 구조

```
crawlkit/            예제가 함께 쓰는 작은 도구
  http.py            요청 간격 제한과 재시도를 갖춘 세션 (스레드 간 공유 가능)
  export.py          CSV, 엑셀 저장 (머리글 고정, 필터)
  runlog.py          진행 기록을 화면에 찍고 run.log 로 저장
examples/            예제 7개. 화면 해석 함수와 실행부를 나눠 둠
tests/               저장해 둔 실제 페이지로 해석 함수를 검사
  fixtures/          연습용 사이트에서 받아 둔 HTML, JSON
samples/             실제 실행 기록과 결과 앞부분
```

## 만들 때 지킨 기준

- **속도 제한**: `PoliteSession` 이 요청 사이 최소 간격을 지킵니다. 작업자가 여럿이어도 간격은 하나를 함께 씁니다.
- **재시도**: 연결 오류와 429, 5xx 는 간격을 늘려 가며 다시 시도하고, 404 같은 요청 오류는 바로 실패로 처리합니다.
- **검증**: 저장 전에 고유 키로 중복을 없애고 필수값 누락을 세어 기록에 남깁니다.
- **해석과 실행의 분리**: 화면을 읽는 함수는 HTML 이나 JSON 을 받아 값을 돌려주기만 합니다. 그래서 네트워크 없이 테스트할 수 있습니다.
- **기록**: 요청 수, 재시도 수, 걸린 시간을 실행마다 남깁니다.

## 테스트

```bash
pip install -r requirements-dev.txt
ruff check .
pytest -q        # 17개, 네트워크를 쓰지 않습니다
```

테스트는 저장해 둔 페이지로 해석 함수를 검사하고, 가짜 시계와 가짜 전송 계층으로 요청 간격과 재시도 동작을 검사합니다. 사이트 구조가 바뀌면 이 테스트는 알려 주지 못하므로, 실제 운영에서는 수집 건수가 평소와 크게 다를 때 알리는 점검을 함께 둡니다.

## 수집할 때 지키는 것

- 사이트 이용약관과 robots.txt 가 수집을 금지하면 수집하지 않습니다.
- 개인정보는 수집하지 않습니다. 로그인은 본인 소유 계정으로만 합니다.
- 캡차나 접근 차단을 우회하지 않습니다.
- 대상 사이트에 부담이 가지 않는 속도로 요청합니다.

이 저장소의 코드는 연습용 사이트에 맞춰 작성했습니다. 다른 사이트에 쓰려면 그 사이트의 약관을 먼저 확인하세요.

## 맞춤 제작

원하는 사이트의 데이터 수집이 필요하면 크몽에서 의뢰할 수 있습니다: https://kmong.com/gig/1007926

## 라이선스

MIT
