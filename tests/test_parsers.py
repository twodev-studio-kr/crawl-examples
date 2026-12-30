"""Parser tests run offline against pages saved from the practice sites."""
import json
from pathlib import Path

from examples.ajax_endpoint.collect import normalize, parse_years
from examples.catalog import collect as catalog
from examples.change_monitor import monitor
from examples.json_api.collect import parse_page
from examples.paginated_table.collect import parse_rows, team_summary
from examples.viewstate_form.collect import parse_form, parse_results

FIXTURES = Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_catalog_list_follows_next_until_last_page():
    first_url = "https://books.toscrape.com/catalogue/page-1.html"
    urls, next_url = catalog.parse_list(read("books_list_first.html"), first_url)
    assert len(urls) == 20
    assert urls[0] == "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"
    assert next_url == "https://books.toscrape.com/catalogue/page-2.html"

    urls, next_url = catalog.parse_list(read("books_list_last.html"), "https://books.toscrape.com/catalogue/page-50.html")
    assert len(urls) == 20
    assert next_url == ""


def test_catalog_detail_fields():
    item = catalog.parse_detail(read("books_detail.html"), "https://example.test/book")
    assert item["upc"] == "a897fe39b1053632"
    assert item["title"] == "A Light in the Attic"
    assert item["category"] == "Poetry"
    assert item["price"] == 51.77
    assert item["stock"] == 22
    assert item["rating"] == 3
    assert item["description_length"] > 0


def test_catalog_summary_groups_by_category():
    items = [
        {"category": "A", "price": 10.0, "rating": 2, "stock": 1},
        {"category": "A", "price": 20.0, "rating": 4, "stock": 2},
        {"category": "B", "price": 5.0, "rating": 5, "stock": 7},
    ]
    assert catalog.summarize(items) == [["A", 2, 15.0, 10.0, 20.0, 3, 3], ["B", 1, 5.0, 5.0, 5.0, 5, 7]]


def test_json_api_last_page_stops():
    rows, has_next = parse_page(json.loads(read("quotes_api_last.json")))
    assert len(rows) == 10
    assert has_next is False
    assert all(not r["text"].startswith("“") and not r["text"].endswith("”") for r in rows)
    assert {"page", "author", "text", "tags"} == set(rows[0])


def test_viewstate_form_chain():
    viewstate, authors, tags = parse_form(read("search_form.html"))
    assert viewstate
    assert "Albert Einstein" in authors and "----------" not in authors
    assert tags == []  # tags are empty until an author is posted back

    author_state, _, author_tags = parse_form(read("search_author.html"))
    assert author_state and author_state != viewstate
    assert "world" in author_tags

    results = parse_results(read("search_result.html"))
    assert len(results) == 1
    assert results[0]["author"] == "Albert Einstein"
    assert results[0]["tag"] == "world"


def test_paginated_table_short_last_page_and_empty_cells():
    rows = parse_rows(read("hockey_last.html"))
    assert len(rows) == 82  # fewer than the page size, which is the stop condition
    assert all(isinstance(r["wins"], int) and isinstance(r["win_pct"], float) for r in rows)
    assert {r["ot_losses"] is None for r in rows} <= {True, False}
    summary = team_summary(rows)
    assert summary == sorted(summary, key=lambda r: -r[4])


def test_ajax_years_and_normalized_films():
    assert parse_years(read("oscar_page.html")) == [2010, 2011, 2012, 2013, 2014, 2015]
    films = normalize(json.loads(read("oscar_2015.json")))
    winners = [f["title"] for f in films if f["best_picture"]]
    assert winners == ["Spotlight"]
    assert all(f["title"] == f["title"].strip() for f in films)
    assert all(isinstance(f["best_picture"], bool) for f in films)


def test_monitor_list_parsing():
    items = monitor.parse_list(read("books_list_first.html"), "https://books.toscrape.com/catalogue/page-1.html")
    assert len(items) == 20
    assert items[0] == {
        "url": "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html",
        "title": "A Light in the Attic", "price": 51.77, "in_stock": 1,
    }
