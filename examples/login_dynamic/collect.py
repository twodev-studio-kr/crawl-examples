"""Collect a login-gated, JavaScript-rendered site with a real browser.

Target is quotes.toscrape.com, a public sandbox built for scraping practice.
The /js/ pages render their content with JavaScript, so plain HTTP requests see nothing.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

from crawlkit import RunLog, write_csv, write_xlsx

BASE = "https://quotes.toscrape.com"
OUT = Path(__file__).resolve().parent / "out"


def main() -> None:
    parser = argparse.ArgumentParser(description="로그인·동적 페이지 수집 프로그램")
    parser.add_argument("--user", default="demo")
    parser.add_argument("--password", default="demo")
    parser.add_argument("--max-pages", type=int, default=0, help="0이면 끝까지")
    parser.add_argument("--show", action="store_true", help="브라우저 창을 띄워서 실행")
    args = parser.parse_args()

    OUT.mkdir(exist_ok=True)
    log = RunLog()
    started = time.time()
    rows: list[dict] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=not args.show)
        page = browser.new_page(viewport={"width": 1200, "height": 800})

        log("1/3 로그인 중")
        page.goto(f"{BASE}/login")
        page.fill("#username", args.user)
        page.fill("#password", args.password)
        page.click("input[type=submit]")
        page.wait_for_selector("a[href='/logout']", timeout=10_000)
        log("    로그인 확인 (로그아웃 버튼 표시됨)")

        log("2/3 동적 페이지 수집 중")
        page.goto(f"{BASE}/js/")
        number = 1
        while True:
            for attempt in range(1, 4):
                try:
                    page.wait_for_selector(".quote", timeout=8_000)
                    break
                except PlaywrightTimeout:
                    log(f"    {number}페이지 로딩 지연, 재시도 {attempt}/3")
                    page.reload()
            else:
                raise RuntimeError(f"{number}페이지를 불러오지 못했습니다")
            found = page.eval_on_selector_all(
                ".quote",
                """els => els.map(e => ({
                    quote: e.querySelector('.text').innerText.replace(/^“|”$/g, ''),
                    author: e.querySelector('.author').innerText,
                    tags: [...e.querySelectorAll('.tag')].map(t => t.innerText).join(', ')
                }))""",
            )
            for item in found:
                item["page"] = number
            rows.extend(found)
            log(f"    [page {number:>2}] +{len(found)}건  누적 {len(rows)}건")
            if number == 1:
                page.screenshot(path=str(OUT / "browser.png"))
            next_link = page.query_selector("li.next > a")
            if next_link is None or (args.max_pages and number >= args.max_pages):
                break
            next_link.click()
            page.wait_for_url(f"**/js/page/{number + 1}/")
            number += 1
        browser.close()

    log("3/3 파일 저장 중")
    unique = list({(r["quote"], r["author"]): r for r in rows}.values())
    fields = ["page", "author", "quote", "tags"]
    write_csv(OUT / "quotes.csv", unique, fields)
    write_xlsx(OUT / "quotes.xlsx", [
        ("수집 결과", [("페이지", 8), ("작성자", 22), ("문구", 90), ("태그", 40)], [[r[f] for f in fields] for r in unique]),
    ])
    log(f"완료: {len(unique)}건 (중복 {len(rows) - len(unique)}건 제거), {time.time() - started:.0f}초")
    log.save(OUT / "run.log")


if __name__ == "__main__":
    main()
