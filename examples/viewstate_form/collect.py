"""Drive an ASP.NET-style search form that depends on a hidden __VIEWSTATE token.

quotes.toscrape.com/search.aspx has two dependent dropdowns: choosing an author posts the form back and
only then are that author's tags filled in. Each post must carry the __VIEWSTATE value from the previous
response, so the crawl is a chain: page -> author postback -> tag search, repeated for every author.

    python -m examples.viewstate_form.collect [--max-authors N]
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from bs4 import BeautifulSoup

from crawlkit import PoliteSession, RunLog, write_csv, write_xlsx

BASE = "https://quotes.toscrape.com"
OUT = Path(__file__).resolve().parent / "out"
FIELDS = ["author", "tag", "quote"]
PLACEHOLDER = "----------"


def parse_form(html: str) -> tuple[str, list[str], list[str]]:
    """Return (viewstate, author options, tag options) without the placeholder entries."""
    soup = BeautifulSoup(html, "lxml")
    viewstate = soup.select_one("input#__VIEWSTATE")["value"]

    def options(select_id: str) -> list[str]:
        return [o.get("value") or o.get_text(strip=True) for o in soup.select(f"select#{select_id} option")
                if (o.get("value") or o.get_text(strip=True)) != PLACEHOLDER]

    return viewstate, options("author"), options("tag")


def parse_results(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    return [{
        "quote": q.select_one(".content").get_text(strip=True).strip("“”"),
        "author": q.select_one(".author").get_text(strip=True),
        "tag": q.select_one(".tag").get_text(strip=True),
    } for q in soup.select("div.quote")]


def main() -> None:
    parser = argparse.ArgumentParser(description="숨은 값이 필요한 검색 폼 수집")
    parser.add_argument("--max-authors", type=int, default=0, help="작성자 수 제한 (0이면 전체)")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    log = RunLog()
    started = time.time()
    http = PoliteSession(min_interval=0.3)

    log("1/3 검색 폼에서 작성자 목록과 숨은 값 읽기")
    viewstate, authors, _ = parse_form(http.get(f"{BASE}/search.aspx").text)
    if args.max_authors:
        authors = authors[:args.max_authors]
    log(f"    작성자 {len(authors)}명")

    log("2/3 작성자별로 태그 목록을 받아 온 뒤 태그마다 검색")
    rows: list[dict] = []
    for index, author in enumerate(authors, start=1):
        # Postback: choosing the author returns a fresh viewstate plus that author's tags.
        res = http.post(f"{BASE}/filter.aspx", data={"author": author, "tag": PLACEHOLDER, "__VIEWSTATE": viewstate})
        author_state, _, tags = parse_form(res.text)
        for tag in tags:
            found = parse_results(http.post(f"{BASE}/filter.aspx", data={
                "author": author, "tag": tag, "submit_button": "Search", "__VIEWSTATE": author_state}).text)
            rows.extend(found)
        if index % 10 == 0 or index == len(authors):
            log(f"    작성자 {index:>2}/{len(authors)}  누적 {len(rows)}건")

    log("3/3 저장")
    unique = list({(r["author"], r["tag"], r["quote"]): r for r in rows}.values())
    write_csv(OUT / "quotes_by_tag.csv", unique, FIELDS)
    write_xlsx(OUT / "quotes_by_tag.xlsx", [
        ("수집 결과", [("작성자", 24), ("태그", 18), ("문구", 90)], [[r[f] for f in FIELDS] for r in unique]),
    ])
    log(f"완료: {len(unique)}건 (작성자·태그 조합 기준, 중복 {len(rows) - len(unique)}건 제거), "
        f"요청 {http.request_count}회, {time.time() - started:.0f}초")
    log.save(OUT / "run.log")


if __name__ == "__main__":
    main()
