"""Collect data a page loads with AJAX, by calling the endpoint the page itself calls.

scrapethissite.com/pages/ajax-javascript shows Oscar-winning films per year. The HTML has only the year
links; clicking one fetches JSON from the same URL with ?ajax=true&year=YYYY. We read the year list from
the HTML and request each year's JSON directly.

    python -m examples.ajax_endpoint.collect
"""
from __future__ import annotations

import time
from pathlib import Path

from bs4 import BeautifulSoup

from crawlkit import PoliteSession, RunLog, attr, write_csv, write_xlsx

URL = "https://www.scrapethissite.com/pages/ajax-javascript/"
OUT = Path(__file__).resolve().parent / "out"
FIELDS = ["year", "title", "nominations", "awards", "best_picture"]


def parse_years(html: str) -> list[int]:
    return sorted(int(attr(a, "id")) for a in BeautifulSoup(html, "lxml").select("a.year-link"))


def normalize(films: list[dict]) -> list[dict]:
    """Titles come padded with spaces, and best_picture is present only on the winner."""
    return [{
        "year": f["year"],
        "title": f["title"].strip(),
        "nominations": f["nominations"],
        "awards": f["awards"],
        "best_picture": bool(f.get("best_picture", False)),
    } for f in films]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    log = RunLog()
    started = time.time()
    http = PoliteSession(min_interval=0.5)
    log("1/3 화면에서 연도 목록 읽기")
    years = parse_years(http.get(URL).text)
    log(f"    {years[0]}~{years[-1]}년, {len(years)}개 연도")

    log("2/3 연도별 데이터 요청")
    rows: list[dict] = []
    for year in years:
        found = normalize(http.get(URL, params={"ajax": "true", "year": year}).json())
        rows.extend(found)
        winner = next((f["title"] for f in found if f["best_picture"]), "-")
        log(f"    {year}  {len(found):>2}편  작품상: {winner}")

    log("3/3 저장")
    rows.sort(key=lambda r: (r["year"], -r["awards"], r["title"]))
    write_csv(OUT / "oscar_films.csv", rows, FIELDS)
    write_xlsx(OUT / "oscar_films.xlsx", [
        ("수상작", [("연도", 8), ("제목", 46), ("후보 수", 9), ("수상 수", 9), ("작품상", 9)],
         [[r["year"], r["title"], r["nominations"], r["awards"], "O" if r["best_picture"] else ""] for r in rows]),
    ])
    log(f"완료: {len(rows)}편, 요청 {http.request_count}회, {time.time() - started:.0f}초")
    log.save(OUT / "run.log")


if __name__ == "__main__":
    main()
