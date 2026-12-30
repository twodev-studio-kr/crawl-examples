"""Strict lookups turn a changed page layout into a clear error instead of a silent wrong value."""
import pytest
from bs4 import BeautifulSoup

from crawlkit import ParseError, attr, one, text
from examples.catalog.collect import parse_detail


def soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def test_lookups_return_values_when_present():
    page = soup('<div><a class="x" href="/p/1"> Hello </a></div>')
    assert text(page, "a.x") == "Hello"
    assert attr(one(page, "a.x"), "href") == "/p/1"


def test_missing_element_names_the_selector():
    with pytest.raises(ParseError, match="h1.title"):
        text(soup("<div></div>"), "h1.title")


def test_missing_attribute_names_the_attribute():
    with pytest.raises(ParseError, match="href"):
        attr(one(soup("<a>no link</a>"), "a"), "href")


def test_detail_parser_fails_loudly_on_unexpected_layout():
    with pytest.raises(ParseError):
        parse_detail("<html><body><p>maintenance</p></body></html>", "https://example.test/book")
