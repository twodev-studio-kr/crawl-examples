"""Scheduled collection that reports only what changed since the previous run.

Each run stores a snapshot of the catalog list (title, price, in stock) in SQLite and compares it with the
previous snapshot: new items, removed items, price changes and stock changes. Meant to run from cron.
The practice site never changes, so `--demo-change` edits the stored snapshot to show what an alert looks like.

    python -m examples.change_monitor.monitor [--pages N] [--demo-change]
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from crawlkit import PoliteSession, RunLog, attr, one, text

BASE = "https://books.toscrape.com/catalogue/"
OUT = Path(__file__).resolve().parent / "out"
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT NOT NULL, items INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS snapshot (
  run_id INTEGER NOT NULL REFERENCES runs(id), url TEXT NOT NULL, title TEXT NOT NULL,
  price REAL NOT NULL, in_stock INTEGER NOT NULL, PRIMARY KEY (run_id, url));
"""


def parse_list(html: str, page_url: str) -> list[dict]:
    items = []
    for pod in BeautifulSoup(html, "lxml").select("article.product_pod"):
        link = one(pod, "h3 a")
        items.append({
            "url": urljoin(page_url, attr(link, "href")),
            "title": attr(link, "title"),
            "price": float(re.sub(r"[^\d.]", "", text(pod, "p.price_color"))),
            "in_stock": int("In stock" in text(pod, "p.availability")),
        })
    return items


def diff(previous: dict[str, dict], current: dict[str, dict]) -> dict[str, list]:
    """Compare two snapshots keyed by URL."""
    shared = previous.keys() & current.keys()
    return {
        "new": [current[u] for u in current.keys() - previous.keys()],
        "removed": [previous[u] for u in previous.keys() - current.keys()],
        "price": [(previous[u], current[u]) for u in shared if previous[u]["price"] != current[u]["price"]],
        "stock": [(previous[u], current[u]) for u in shared if previous[u]["in_stock"] != current[u]["in_stock"]],
    }


def format_alert(changes: dict[str, list]) -> list[str]:
    lines = []
    lines += [f"[신규] {i['title']} £{i['price']:.2f}" for i in changes["new"]]
    lines += [f"[삭제] {i['title']}" for i in changes["removed"]]
    lines += [f"[가격] {new['title']} £{old['price']:.2f} → £{new['price']:.2f} ({new['price'] - old['price']:+.2f})"
              for old, new in changes["price"]]
    lines += [f"[재고] {new['title']} {'품절 → 입고' if new['in_stock'] else '판매중 → 품절'}" for _, new in changes["stock"]]
    return lines


def load_snapshot(db: sqlite3.Connection, run_id: int) -> dict[str, dict]:
    rows = db.execute("SELECT url, title, price, in_stock FROM snapshot WHERE run_id = ?", (run_id,))
    return {url: {"url": url, "title": title, "price": price, "in_stock": stock} for url, title, price, stock in rows}


def save_snapshot(db: sqlite3.Connection, items: list[dict]) -> int:
    run_id = db.execute("INSERT INTO runs (started_at, items) VALUES (?, ?)",
                        (datetime.now().isoformat(timespec="seconds"), len(items))).lastrowid
    if run_id is None:
        raise RuntimeError("run row was not inserted")
    db.executemany("INSERT INTO snapshot VALUES (?, ?, ?, ?, ?)",
                   [(run_id, i["url"], i["title"], i["price"], i["in_stock"]) for i in items])
    db.commit()
    return run_id


def demo_change(db: sqlite3.Connection, run_id: int) -> None:
    """Rewrite the stored snapshot so the next comparison has something to report."""
    urls = [r[0] for r in db.execute("SELECT url FROM snapshot WHERE run_id = ? ORDER BY url LIMIT 3", (run_id,))]
    db.execute("UPDATE snapshot SET price = price + 5 WHERE run_id = ? AND url = ?", (run_id, urls[0]))
    db.execute("UPDATE snapshot SET in_stock = 0 WHERE run_id = ? AND url = ?", (run_id, urls[1]))
    db.execute("DELETE FROM snapshot WHERE run_id = ? AND url = ?", (run_id, urls[2]))
    db.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="변경분만 알려 주는 정기 수집")
    parser.add_argument("--pages", type=int, default=5, help="수집할 목록 페이지 수")
    parser.add_argument("--demo-change", action="store_true", help="직전 기록을 일부 바꿔 알림 예시를 만든다")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    log = RunLog()
    started = time.time()
    db = sqlite3.connect(OUT / "monitor.db")
    db.executescript(SCHEMA)
    previous_id = db.execute("SELECT MAX(id) FROM runs").fetchone()[0]
    if previous_id and args.demo_change:
        demo_change(db, previous_id)
        log("직전 기록 3건을 바꿔 둠 (가격 1건, 재고 1건, 삭제 1건) - 알림 예시용")

    http = PoliteSession(min_interval=0.3)
    items: list[dict] = []
    for page in range(1, args.pages + 1):
        page_url = urljoin(BASE, f"page-{page}.html")
        items.extend(parse_list(http.get(page_url).text, page_url))
    log(f"수집: 목록 {args.pages}페이지, 상품 {len(items)}개")

    current = {i["url"]: i for i in items}
    run_id = save_snapshot(db, list(current.values()))
    if not previous_id:
        log(f"첫 실행이라 비교 대상이 없습니다. 기록 #{run_id} 저장")
    else:
        alert = format_alert(diff(load_snapshot(db, previous_id), current))
        log(f"기록 #{previous_id} 과 비교: 변경 {len(alert)}건")
        for line in alert:
            log("    " + line)
        if alert:
            with (OUT / "alerts.log").open("a", encoding="utf-8") as fh:
                fh.write(f"{datetime.now():%Y-%m-%d %H:%M} 변경 {len(alert)}건\n" + "\n".join(alert) + "\n\n")
    log(f"완료: 요청 {http.request_count}회, {time.time() - started:.0f}초")
    log.save(OUT / "run.log")


if __name__ == "__main__":
    main()
