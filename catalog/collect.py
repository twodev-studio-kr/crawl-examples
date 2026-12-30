"""Full-catalog crawl of an online bookstore: every list page plus every product detail page.

Target is books.toscrape.com, a public sandbox store built for crawling.
List pages give the product URLs; detail pages give UPC, prices, stock count, category and rating.
Detail pages are fetched with a small worker pool, and every request retries with backoff.
"""
from __future__ import annotations

import csv
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from statistics import mean
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BASE = "https://books.toscrape.com/"
OUT = Path(__file__).resolve().parent / "out"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; catalog-collector/1.0)"}
RATING = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
WORKERS = 6


def get(session: requests.Session, url: str, retries: int = 4) -> BeautifulSoup:
    last: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            res = session.get(url, headers=HEADERS, timeout=20)
            res.raise_for_status()
            res.encoding = "utf-8"
            return BeautifulSoup(res.text, "lxml")
        except requests.RequestException as exc:
            last = exc
            time.sleep(0.8 * attempt)
    raise RuntimeError(f"{url} failed after {retries} tries: {last}")


def list_product_urls(session: requests.Session, log) -> list[str]:
    urls: list[str] = []
    page_url = urljoin(BASE, "catalogue/page-1.html")
    number = 1
    while page_url:
        soup = get(session, page_url)
        found = [urljoin(page_url, a["href"]) for a in soup.select("article.product_pod h3 a")]
        urls.extend(found)
        if number % 10 == 0 or not soup.select_one("li.next a"):
            log(f"    목록 {number:>2}페이지까지 상품 주소 {len(urls):>4}개 확보")
        nxt = soup.select_one("li.next a")
        page_url = urljoin(page_url, nxt["href"]) if nxt else ""
        number += 1
    return urls


def parse_detail(session: requests.Session, url: str) -> dict:
    soup = get(session, url)
    info = {row.th.get_text(strip=True): row.td.get_text(strip=True) for row in soup.select("table.table tr")}
    crumbs = [a.get_text(strip=True) for a in soup.select("ul.breadcrumb li a")]
    stock = re.search(r"\((\d+) available\)", info.get("Availability", ""))
    rating_tag = soup.select_one("p.star-rating")
    rating = next((RATING[c] for c in rating_tag.get("class", []) if c in RATING), 0) if rating_tag else 0
    desc = soup.select_one("#product_description ~ p")
    return {
        "upc": info.get("UPC", ""),
        "title": soup.select_one("div.product_main h1").get_text(strip=True),
        "category": crumbs[-1] if len(crumbs) >= 3 else "",
        "price": float(re.sub(r"[^\d.]", "", info.get("Price (incl. tax)", "0")) or 0),
        "price_excl_tax": float(re.sub(r"[^\d.]", "", info.get("Price (excl. tax)", "0")) or 0),
        "stock": int(stock.group(1)) if stock else 0,
        "rating": rating,
        "reviews": int(info.get("Number of reviews", "0") or 0),
        "description_length": len(desc.get_text(strip=True)) if desc else 0,
        "url": url,
    }


def write_excel(items: list[dict], path: Path) -> None:
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78")
    wb = Workbook()
    ws = wb.active
    ws.title = "상품 전체"
    columns = [("상품코드(UPC)", 20), ("상품명", 60), ("카테고리", 20), ("판매가(£)", 11), ("세전가(£)", 11),
               ("재고", 8), ("평점", 7), ("설명 글자수", 12), ("상품 링크", 12)]
    ws.append([c for c, _ in columns])
    for item in items:
        ws.append([item["upc"], item["title"], item["category"], item["price"], item["price_excl_tax"],
                   item["stock"], item["rating"], item["description_length"], "바로가기"])
        ws.cell(ws.max_row, 9).hyperlink = item["url"]
        ws.cell(ws.max_row, 9).font = Font(color="0563C1", underline="single")
        if item["stock"] <= 3:
            ws.cell(ws.max_row, 6).fill = PatternFill("solid", fgColor="FDE9D9")
            ws.cell(ws.max_row, 6).font = Font(bold=True, color="C00000")
    for idx, (_, width) in enumerate(columns, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    for row in ws.iter_rows(min_row=2, min_col=4, max_col=5):
        for cell in row:
            cell.number_format = "0.00"

    summary = wb.create_sheet("카테고리 요약")
    summary.append(["카테고리", "상품 수", "평균 판매가(£)", "최저가(£)", "최고가(£)", "평균 평점", "총 재고"])
    groups: dict[str, list[dict]] = {}
    for item in items:
        groups.setdefault(item["category"], []).append(item)
    for name, rows in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        prices = [r["price"] for r in rows]
        summary.append([name, len(rows), round(mean(prices), 2), min(prices), max(prices),
                        round(mean(r["rating"] for r in rows), 2), sum(r["stock"] for r in rows)])
    for col, width in zip("ABCDEFG", (22, 10, 16, 12, 12, 11, 10)):
        summary.column_dimensions[col].width = width
    for sheet in (ws, summary):
        for cell in sheet[1]:
            cell.font, cell.fill = head_font, head_fill
            cell.alignment = Alignment(horizontal="center")
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
    wb.save(path)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    lines: list[str] = []

    def log(message: str) -> None:
        lines.append(f"{datetime.now():%H:%M:%S} {message}")
        print(lines[-1], flush=True)

    started = time.time()
    session = requests.Session()
    log("1/3 목록 페이지에서 상품 주소 수집")
    urls = list_product_urls(session, log)
    log(f"2/3 상세 페이지 {len(urls):,}개 수집 (동시 {WORKERS}개)")
    items: list[dict] = []
    failed: list[str] = []

    def work(url: str) -> dict | None:
        try:
            return parse_detail(session, url)
        except Exception:
            failed.append(url)
            return None

    with ThreadPoolExecutor(WORKERS) as pool:
        for done, item in enumerate(pool.map(work, urls), start=1):
            if item:
                items.append(item)
            if done % 200 == 0 or done == len(urls):
                log(f"    상세 {done:>4}/{len(urls)}  성공 {len(items):>4}  실패 {len(failed)}")
    unique = list({i["upc"]: i for i in items}.values())
    log("3/3 검증 및 저장")
    log(f"    중복 제거 {len(items) - len(unique)}건, 필수값 누락 {sum(1 for i in unique if not i['upc'] or not i['price'])}건")
    write_excel(unique, OUT / "상품카탈로그.xlsx")
    with (OUT / "상품카탈로그.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(unique[0]))
        writer.writeheader()
        writer.writerows(unique)
    log(f"완료: 상품 {len(unique):,}개, 요청 {len(urls) + 50:,}회, {time.time() - started:.0f}초")
    (OUT / "run.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
