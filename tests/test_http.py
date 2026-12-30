"""Rate limiting and retry behaviour of PoliteSession, with a fake transport and a fake clock."""
import pytest
import requests

from crawlkit import FetchError, PoliteSession


class FakeResponse:
    def __init__(self, status: int) -> None:
        self.status_code = status

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


class FakeSession:
    def __init__(self, outcomes: list) -> None:
        self.outcomes = list(outcomes)
        self.headers: dict = {}
        self.calls = 0

    def request(self, method, url, **kwargs):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return FakeResponse(outcome)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def make(outcomes: list, **kwargs) -> tuple[PoliteSession, FakeSession, FakeClock]:
    fake, clock = FakeSession(outcomes), FakeClock()
    return PoliteSession(session=fake, sleep=clock.sleep, clock=clock.clock, **kwargs), fake, clock


def test_sets_user_agent():
    http, fake, _ = make([200])
    assert "crawl-examples" in fake.headers["User-Agent"]
    assert http.get("https://example.test").status_code == 200


def test_requests_are_spaced_by_min_interval():
    http, _, clock = make([200, 200, 200], min_interval=0.5)
    for _ in range(3):
        http.get("https://example.test")
    assert clock.sleeps == [0.5, 0.5]
    assert http.request_count == 3


def test_retries_transient_failures_then_succeeds():
    http, fake, clock = make([503, requests.ConnectionError("reset"), 200], min_interval=0, backoff=1.0)
    assert http.get("https://example.test").status_code == 200
    assert fake.calls == 3
    assert http.retry_count == 2
    assert clock.sleeps == [1.0, 2.0]  # backoff grows with each attempt


def test_gives_up_after_configured_retries():
    http, fake, _ = make([500, 500, 500], min_interval=0, retries=3)
    with pytest.raises(FetchError, match="failed after 3 tries"):
        http.get("https://example.test")
    assert fake.calls == 3


def test_client_errors_are_not_retried():
    http, fake, _ = make([404, 200], min_interval=0)
    with pytest.raises(requests.HTTPError):
        http.get("https://example.test")
    assert fake.calls == 1
