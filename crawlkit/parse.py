"""Strict HTML lookups: fail with a clear message when the page structure changes."""
from __future__ import annotations

from bs4.element import Tag


class ParseError(ValueError):
    """An expected element or attribute is missing from the page."""


def one(node: Tag, css: str) -> Tag:
    found = node.select_one(css)
    if found is None:
        raise ParseError(f"element not found: {css}")
    return found


def text(node: Tag, css: str) -> str:
    return one(node, css).get_text(strip=True)


def attr(tag: Tag, name: str) -> str:
    value = tag.get(name)
    if not isinstance(value, str):
        raise ParseError(f"attribute not found: {name} on <{tag.name}>")
    return value
