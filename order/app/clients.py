import logging
import os
import threading
import time

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from .logging_setup import trace_id_var

SUPPLIER_URL = os.getenv("SUPPLIER_URL", "http://localhost:8001")
BUDGET_URL = os.getenv("BUDGET_URL", "http://localhost:8002")

TIMEOUT = httpx.Timeout(3.0, connect=1.0)

log = logging.getLogger("order")


class DependencyError(Exception):
    """A dependency stayed unavailable after all retries."""


class CircuitOpenError(DependencyError):
    """The circuit is open, so the call was rejected without being tried."""


class CircuitBreaker:
    def __init__(self, name: str, failure_threshold: int = 3, reset_timeout: float = 10.0):
        self.name = name
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self.state = "closed"
        self.failures = 0
        self.opened_at = 0.0
        self._probe_in_flight = False
        self._lock = threading.Lock()  # FastAPI runs sync endpoints in threads

    def _set_state(self, new_state: str):
        if new_state != self.state:
            log.warning(
                "circuit state change",
                extra={"fields": {"breaker": self.name, "from": self.state, "to": new_state}},
            )
            self.state = new_state

    def before_call(self):
        with self._lock:
            if self.state == "open":
                if time.monotonic() - self.opened_at < self.reset_timeout:
                    raise CircuitOpenError(f"{self.name}: circuit open")
                self._set_state("half_open")
                self._probe_in_flight = True  # this caller is the probe
                return
            if self.state == "half_open":
                if self._probe_in_flight:
                    raise CircuitOpenError(f"{self.name}: circuit open")
                self._probe_in_flight = True

    def record_success(self):
        with self._lock:
            self.failures = 0
            self._probe_in_flight = False
            self._set_state("closed")

    def record_failure(self):
        with self._lock:
            self.failures += 1
            self._probe_in_flight = False
            if self.state == "half_open" or self.failures >= self.failure_threshold:
                self.opened_at = time.monotonic()
                self._set_state("open")


supplier_breaker = CircuitBreaker("supplier")
budget_breaker = CircuitBreaker("budget")


def _call(method: str, url: str, **kwargs) -> httpx.Response:
    with httpx.Client(
        timeout=TIMEOUT, headers={"X-Trace-ID": trace_id_var.get()}
    ) as client:
        resp = client.request(method, url, **kwargs)
    # 4xx is returned to the caller; only 5xx raises (and is retried)
    if resp.status_code >= 500:
        resp.raise_for_status()
    return resp


@retry(
    retry=retry_if_exception_type((httpx.RequestError, httpx.HTTPStatusError)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=0.2, max=2),
    reraise=True,
)
def _call_with_retry(method: str, url: str, **kwargs) -> httpx.Response:
    return _call(method, url, **kwargs)


def _guarded(breaker: CircuitBreaker, method: str, url: str, **kwargs) -> httpx.Response:
    breaker.before_call()  # raises CircuitOpenError instantly if open
    try:
        resp = _call_with_retry(method, url, **kwargs)
    except (httpx.RequestError, httpx.HTTPStatusError) as e:
        breaker.record_failure()  # one failure = all retries exhausted
        raise DependencyError(f"{breaker.name}: {type(e).__name__}") from e
    breaker.record_success()  # a 404 still means the service is alive
    return resp


def get_supplier(supplier_id: int) -> httpx.Response:
    return _guarded(supplier_breaker, "GET", f"{SUPPLIER_URL}/suppliers/{supplier_id}")


def check_budget(department: str, amount: float) -> httpx.Response:
    return _guarded(
        budget_breaker,
        "POST",
        f"{BUDGET_URL}/budgets/{department}/check",
        params={"amount": amount},
    )