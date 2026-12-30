"""Full-catalog crawl of an online bookstore: every list page plus every product detail page.

Target is books.toscrape.com, a public sandbox store built for crawling practice.
List pages give the product URLs; detail pages give UPC, prices, stock count, category and rating.
Detail pages are fetched with a small worker pool that shares one rate limit.

    python -m examples.catalog.collect [--max-pages N]
"""
from __future__ import annotations

import argparse
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill

from crawlkit import PoliteSession, RunLog, write_csv, write_xlsx

BASE = "https://books.toscrape.com/"
OUT = Path(__file__).resolve().parent / "out"
RATING = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
WORKERS = 6
FIELDS = ["upc", "title", "category", "price", "price_excl_tax", "stock", "rating", "reviews", "description_length", "url"]


def parse_list(html: str, page_url: str) -> tuple[list[str], str]:
    """Return (product URLs on this page, next page URL or '')."""
    soup = BeautifulSoup(html, "lxml")
    urls = [urljoin(page_url, a["href"]) for a in soup.select("article.product_pod h3 a")]
    nxt = soup.select_one("li.next a")
    return urls, urljoin(page_url, nxt["href"]) if nxt else ""


def parse_detail(html: str, url: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    info = {row.th.get_text(strip=True): row.td.get_text(strip=True) for row in soup.select("table.table tr")}
    crumbs = [a.get_text(strip=True) for a in soup.select("ul.breadcrumb li a")]
    stock = re.search(r"\((\d+) available\)", info.get("Availability", ""))
    rating_tag = soup.select_one("p.star-rating")
    rating = next((RATING[c] for c in rating_tag.get("class", []) if c in RATING), 0) if rating_tag else 0
    desc = soup.select_one("#product_description ~ p")

    def money(key: str) -> float:
        return float(re.sub(r"[^\d.]", "", info.get(key, "0")) or 0)

    return {
        "upc": info.get("UPC", ""),
        "title": soup.select_one("div.product_main h1").get_text(strip=True),
        "category": crumbs[-1] if len(crumbs) >= 3 else "",
        "price": money("Price (incl. tax)"),
        "price_excl_tax": money("Price (excl. tax)"),
        "stock": int(stock.group(1)) if stock else 0,
        "rating": rating,
        "reviews": int(info.get("Number of reviews", "0") or 0),
        "description_length": len(desc.get_text(strip=True)) if desc else 0,
        "url": url,
    }


def summarize(items: list[dict]) -> list[list]:
    groups: dict[str, list[dict]] = {}
    for item in items:
        groups.setdefault(item["category"], []).append(item)
    rows = []
    for name, group in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        prices = [g["price"] for g in group]
        rows.append([name, len(group), round(mean(prices), 2), min(prices), max(prices),
                     round(mean(g["rating"] for g in group), 2), sum(g["stock"] for g in group)])
    return rows


def write_excel(items: list[dict], path: Path) -> None:
    write_xlsx(path, [
        ("상품 전체",
         [("상품코드(UPC)", 20), ("상품명", 60), ("카테고리", 20), ("판매가(£)", 11), ("세전가(£)", 11),
          ("재고", 8), ("평점", 7), ("설명 글자수", 12), ("상품 링크", 12)],
         [[i["upc"], i["title"], i["category"], i["price"], i["price_excl_tax"], i["stock"], i["rating"],
           i["description_length"], "바로가기"] for i in items]),
        ("카테고리 요약",
         [("카테고리", 22), ("상품 수", 10), ("평균 판매가(£)", 16), ("최저가(£)", 12), ("최고가(£)", 12),
          ("평균 평점", 11), ("총 재고", 10)],
         summarize(items)),
    ])
    # Second pass for per-cell formatting: links, price format, low-stock highlight.
    wb = load_workbook(path)
    ws = wb["상품 전체"]
    for row, item in zip(ws.iter_rows(min_row=2), items, strict=True):
        row[8].hyperlink = item["url"]
        row[8].font = Font(color="0563C1", underline="single")
        row[3].number_format = row[4].number_format = "0.00"
        if item["stock"] <= 3:
            row[5].fill = PatternFill("solid", fgColor="FDE9D9")
            row[5].font = Font(bold=True, color="C00000")
    wb.save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="온라인 서점 전체 상품 수집")
    parser.add_argument("--max-pages", type=int, default=0, help="목록 페이지 수 제한 (0이면 끝까지)")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    log = RunLog()
    started = time.time()
    http = PoliteSession(min_interval=0.05)

    log("1/3 목록 페이지에서 상품 주소 수집")
    urls: list[str] = []
    page_url, number = urljoin(BASE, "catalogue/page-1.html"), 0
    while page_url and not (args.max_pages and number >= args.max_pages):
        res = http.get(page_url)
        res.encoding = "utf-8"
        found, page_url = parse_list(res.text, page_url)
        urls.extend(found)
        number += 1
        if number % 10 == 0 or not page_url:
            log(f"    목록 {number:>2}페이지까지 상품 주소 {len(urls):>4}개 확보")

    log(f"2/3 상세 페이지 {len(urls):,}개 수집 (동시 {WORKERS}개)")
    items: list[dict] = []
    failed: list[str] = []

    def work(url: str) -> dict | None:
        try:
            res = http.get(url)
            res.encoding = "utf-8"
            return parse_detail(res.text, url)
        except Exception:
            failed.append(url)
            return None

    with ThreadPoolExecutor(WORKERS) as pool:
        for done, item in enumerate(pool.map(work, urls), start=1):
            if item:
                items.append(item)
            if done % 200 == 0 or done == len(urls):
                log(f"    상세 {done:>4}/{len(urls)}  성공 {len(items):>4}  실패 {len(failed)}")

    log("3/3 검증 및 저장")
    unique = list({i["upc"]: i for i in items}.values())
    missing = sum(1 for i in unique if not i["upc"] or not i["price"])
    log(f"    중복 제거 {len(items) - len(unique)}건, 필수값 누락 {missing}건")
    write_excel(unique, OUT / "상품카탈로그.xlsx")
    write_csv(OUT / "상품카탈로그.csv", unique, FIELDS)
    log(f"완료: 상품 {len(unique):,}개, 요청 {http.request_count:,}회 (재시도 {http.retry_count}회), "
        f"{time.time() - started:.0f}초")
    log.save(OUT / "run.log")


if __name__ == "__main__":
    main()
