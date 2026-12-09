import os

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

# Short connect timeout so a dead service fails fast; read timeout for slow ones
TIMEOUT = httpx.Timeout(3.0, connect=1.0)


class DependencyError(Exception):
    """A dependency stayed unavailable after all retries."""


def _is_retryable(exc: BaseException) -> bool:
    # Retry network failures and 5xx. Never retry 4xx: a 404 will not fix itself.
    if isinstance(exc, httpx.RequestError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code >= 500
    return False


def _retry():
    return retry(
        retry=retry_if_exception_type((httpx.RequestError, httpx.HTTPStatusError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.2, max=2),
        reraise=True,
    )


def _call(method: str, url: str, **kwargs) -> httpx.Response:
    with httpx.Client(
        timeout=TIMEOUT, headers={"X-Trace-ID": trace_id_var.get()}
    ) as client:
        resp = client.request(method, url, **kwargs)
    # 404s are returned to the caller; only 5xx raises (and is retried)
    if resp.status_code >= 500:
        resp.raise_for_status()
    return resp


@_retry()
def _call_with_retry(method: str, url: str, **kwargs) -> httpx.Response:
    return _call(method, url, **kwargs)


def get_supplier(supplier_id: int) -> httpx.Response:
    try:
        return _call_with_retry("GET", f"{SUPPLIER_URL}/suppliers/{supplier_id}")
    except (httpx.RequestError, httpx.HTTPStatusError) as e:
        raise DependencyError(f"supplier: {type(e).__name__}") from e


def check_budget(department: str, amount: float) -> httpx.Response:
    try:
        return _call_with_retry(
            "POST",
            f"{BUDGET_URL}/budgets/{department}/check",
            params={"amount": amount},
        )
    except (httpx.RequestError, httpx.HTTPStatusError) as e:
        raise DependencyError(f"budget: {type(e).__name__}") from e