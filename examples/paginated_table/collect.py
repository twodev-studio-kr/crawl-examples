"""Collect a paginated HTML table and compute a per-team summary.

Target is scrapethissite.com/pages/forms, a public sandbox with hockey team records for the 1990-2011 seasons.
The page size is a query parameter, so we ask for 100 rows a page and stop when a page comes back short.

    python -m examples.paginated_table.collect
"""
from __future__ import annotations

import time
from pathlib import Path

from bs4 import BeautifulSoup

from crawlkit import PoliteSession, RunLog, write_csv, write_xlsx

URL = "https://www.scrapethissite.com/pages/forms/"
OUT = Path(__file__).resolve().parent / "out"
PER_PAGE = 100
FIELDS = ["team", "year", "wins", "losses", "ot_losses", "win_pct", "goals_for", "goals_against", "goal_diff"]
CELLS = {"team": "name", "year": "year", "wins": "wins", "losses": "losses", "ot_losses": "ot-losses",
         "win_pct": "pct", "goals_for": "gf", "goals_against": "ga", "goal_diff": "diff"}


def to_number(text: str) -> int | float | None:
    """Empty cells are real in this table (overtime losses did not exist before 1999)."""
    if not text:
        return None
    return float(text) if "." in text else int(text)


def parse_rows(html: str) -> list[dict]:
    rows = []
    for tr in BeautifulSoup(html, "lxml").select("tr.team"):
        cell = {field: tr.select_one(f"td.{css}").get_text(strip=True) for field, css in CELLS.items()}
        rows.append({"team": cell["team"], **{f: to_number(cell[f]) for f in FIELDS[1:]}})
    return rows


def team_summary(rows: list[dict]) -> list[list]:
    teams: dict[str, list[dict]] = {}
    for row in rows:
        teams.setdefault(row["team"], []).append(row)
    out = []
    for name, seasons in teams.items():
        wins, losses = sum(s["wins"] for s in seasons), sum(s["losses"] for s in seasons)
        best = max(seasons, key=lambda s: s["wins"])
        out.append([name, len(seasons), wins, losses, round(wins / (wins + losses), 3), best["year"], best["wins"]])
    return sorted(out, key=lambda r: -r[4])


def main() -> None:
    OUT.mkdir(exist_ok=True)
    log = RunLog()
    started = time.time()
    http = PoliteSession(min_interval=0.5)
    rows: list[dict] = []
    page = 1
    log(f"1/2 표를 한 페이지에 {PER_PAGE}행씩 끝까지 수집")
    while True:
        found = parse_rows(http.get(URL, params={"page_num": page, "per_page": PER_PAGE}).text)
        rows.extend(found)
        log(f"    page {page}  +{len(found)}행  누적 {len(rows)}행")
        if len(found) < PER_PAGE:
            break
        page += 1

    log("2/2 검증 및 저장")
    unique = list({(r["team"], r["year"]): r for r in rows}.values())
    summary = team_summary(unique)
    write_csv(OUT / "hockey_teams.csv", unique, FIELDS)
    season_columns = [("팀", 28), ("연도", 8), ("승", 7), ("패", 7), ("연장패", 9), ("승률", 9),
                      ("득점", 8), ("실점", 8), ("득실차", 9)]
    summary_columns = [("팀", 28), ("시즌 수", 10), ("총 승", 9), ("총 패", 9), ("통산 승률", 11),
                       ("최다승 연도", 13), ("최다승", 9)]
    write_xlsx(OUT / "hockey_teams.xlsx", [
        ("시즌별 기록", season_columns, [[r[f] for f in FIELDS] for r in unique]),
        ("팀별 요약", summary_columns, summary),
    ])
    years = [r["year"] for r in unique]
    log(f"완료: {len(unique)}행 (중복 {len(rows) - len(unique)}건 제거), 팀 {len(summary)}개, {min(years)}~{max(years)}년, "
        f"요청 {http.request_count}회, {time.time() - started:.0f}초")
    log.save(OUT / "run.log")


if __name__ == "__main__":
    main()
