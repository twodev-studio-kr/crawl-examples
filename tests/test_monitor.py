"""Snapshot comparison and storage."""
import sqlite3

from examples.change_monitor import monitor


def item(url: str, price: float = 10.0, in_stock: int = 1) -> dict:
    return {"url": url, "title": url.upper(), "price": price, "in_stock": in_stock}


def snapshot(*items: dict) -> dict[str, dict]:
    return {i["url"]: i for i in items}


def test_diff_reports_each_kind_of_change():
    previous = snapshot(item("a"), item("b", price=10.0), item("c", in_stock=1), item("gone"))
    current = snapshot(item("a"), item("b", price=12.5), item("c", in_stock=0), item("new"))
    changes = monitor.diff(previous, current)
    assert [i["url"] for i in changes["new"]] == ["new"]
    assert [i["url"] for i in changes["removed"]] == ["gone"]
    assert [(old["price"], new["price"]) for old, new in changes["price"]] == [(10.0, 12.5)]
    assert [new["url"] for _, new in changes["stock"]] == ["c"]


def test_diff_of_identical_snapshots_is_empty():
    same = snapshot(item("a"), item("b"))
    assert monitor.format_alert(monitor.diff(same, dict(same))) == []


def test_alert_lines():
    changes = monitor.diff(snapshot(item("b", price=10.0), item("c", in_stock=1)),
                           snapshot(item("b", price=7.5), item("c", in_stock=0), item("n", price=3.0)))
    assert monitor.format_alert(changes) == ["[신규] N £3.00", "[가격] B £10.00 → £7.50 (-2.50)", "[재고] C 판매중 → 품절"]


def test_snapshot_round_trip_and_demo_change():
    db = sqlite3.connect(":memory:")
    db.executescript(monitor.SCHEMA)
    items = [item("a"), item("b"), item("c"), item("d")]
    run_id = monitor.save_snapshot(db, items)
    assert monitor.load_snapshot(db, run_id) == snapshot(*items)

    monitor.demo_change(db, run_id)
    changes = monitor.diff(monitor.load_snapshot(db, run_id), snapshot(*items))
    assert (len(changes["price"]), len(changes["stock"]), len(changes["new"]), len(changes["removed"])) == (1, 1, 1, 0)
