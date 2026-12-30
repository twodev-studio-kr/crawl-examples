"""HTTP session that spaces requests out and retries transient failures."""
from __future__ import annotations

import threading
import time

import requests

USER_AGENT = "Mozilla/5.0 (compatible; crawl-examples/1.0)"
RETRY_STATUS = {429, 500, 502, 503, 504}


class FetchError(RuntimeError):
    """Raised when a URL still fails after every retry."""


class PoliteSession:
    """Wrap requests.Session with a minimum interval between requests and retry with backoff.

    The interval is enforced across threads, so a worker pool cannot exceed the configured rate.
    """

    def __init__(self, min_interval: float = 0.2, retries: int = 4, backoff: float = 0.8, timeout: float = 20.0,
                 session: requests.Session | None = None, sleep=time.sleep, clock=time.monotonic) -> None:
        self.min_interval = min_interval
        self.retries = retries
        self.backoff = backoff
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", USER_AGENT)
        self.request_count = 0
        self.retry_count = 0
        self._sleep = sleep
        self._clock = clock
        self._lock = threading.Lock()
        self._next_slot = 0.0

    def _wait_for_slot(self) -> None:
        with self._lock:
            now = self._clock()
            wait = max(0.0, self._next_slot - now)
            self._next_slot = max(now, self._next_slot) + self.min_interval
            self.request_count += 1
        if wait:
            self._sleep(wait)

    def request(self, method: str, url: str, **kwargs) -> requests.Response:
        kwargs.setdefault("timeout", self.timeout)
        last: Exception | str = "no attempt"
        for attempt in range(1, self.retries + 1):
            self._wait_for_slot()
            try:
                res = self.session.request(method, url, **kwargs)
                if res.status_code not in RETRY_STATUS:
                    res.raise_for_status()
                    return res
                last = f"HTTP {res.status_code}"
            except requests.HTTPError:
                raise
            except requests.RequestException as exc:
                last = exc
            if attempt < self.retries:
                with self._lock:
                    self.retry_count += 1
                self._sleep(self.backoff * attempt)
        raise FetchError(f"{url} failed after {self.retries} tries: {last}")

    def get(self, url: str, **kwargs) -> requests.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> requests.Response:
        return self.request("POST", url, **kwargs)
