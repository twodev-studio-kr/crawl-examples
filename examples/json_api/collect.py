"""Collect through the JSON API that backs an infinite-scroll page.

quotes.toscrape.com/scroll loads more items as you scroll. The browser is not needed: the page calls
/api/quotes?page=N, so we call the same endpoint and follow `has_next` until it turns false.

    python -m examples.json_api.collect
"""
from __future__ import annotations

import time
from collections import Counter
from pathlib import Path

from crawlkit import PoliteSession, RunLog, write_csv, write_xlsx

API = "https://quotes.toscrape.com/api/quotes"
OUT = Path(__file__).resolve().parent / "out"
FIELDS = ["page", "author", "text", "tags"]


def parse_page(payload: dict) -> tuple[list[dict], bool]:
    """Flatten one API response into rows. Returns (rows, has_next)."""
    rows = [{
        "page": payload["page"],
        "author": q["author"]["name"],
        "text": q["text"].strip("“”"),
        "tags": ", ".join(q["tags"]),
    } for q in payload["quotes"]]
    return rows, bool(payload.get("has_next"))


def main() -> None:
    OUT.mkdir(exist_ok=True)
    log = RunLog()
    started = time.time()
    http = PoliteSession(min_interval=0.3)
    rows: list[dict] = []
    page, has_next = 1, True
    log("1/2 API 페이지를 끝까지 따라가며 수집")
    while has_next:
        found, has_next = parse_page(http.get(API, params={"page": page}).json())
        rows.extend(found)
        log(f"    page {page:>2}  +{len(found)}건  누적 {len(rows)}건  다음 페이지 {'있음' if has_next else '없음'}")
        page += 1

    log("2/2 저장")
    unique = list({(r["author"], r["text"]): r for r in rows}.values())
    by_author = Counter(r["author"] for r in unique).most_common()
    write_csv(OUT / "quotes_api.csv", unique, FIELDS)
    write_xlsx(OUT / "quotes_api.xlsx", [
        ("수집 결과", [("페이지", 8), ("작성자", 24), ("문구", 90), ("태그", 40)], [[r[f] for f in FIELDS] for r in unique]),
        ("작성자별 건수", [("작성자", 28), ("건수", 8)], by_author),
    ])
    log(f"완료: {len(unique)}건 (중복 {len(rows) - len(unique)}건 제거), 작성자 {len(by_author)}명, "
        f"요청 {http.request_count}회, {time.time() - started:.0f}초")
    log.save(OUT / "run.log")


if __name__ == "__main__":
    main()
