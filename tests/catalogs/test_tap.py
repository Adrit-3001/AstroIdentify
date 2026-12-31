"""Retries of temporary catalogue-service failures (no network, no real waiting)."""

from __future__ import annotations

import io
import urllib.error

import pytest

from astroidentify.catalogs import tap
from astroidentify.exceptions import CatalogQueryError, CatalogTimeoutError


def _http(code: int, **headers: str) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://x", code, "no", headers, io.BytesIO(b"details"))


@pytest.fixture
def service(monkeypatch):
    """``service(outcomes)`` scripts the answers; returns the lists of calls and waits."""

    def script(*outcomes):
        calls, waits, left = [], [], list(outcomes)

        def urlopen(request, timeout):
            calls.append(request.full_url)
            outcome = left.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return io.BytesIO(outcome)

        monkeypatch.setattr(tap.urllib.request, "urlopen", urlopen)
        monkeypatch.setattr(tap.time, "sleep", waits.append)
        return calls, waits

    return script


def _fetch() -> bytes:
    return tap.tap_fetch("https://x/sync", {"QUERY": "q"}, 5, "Test service")


def test_temporary_failures_are_retried(service) -> None:
    dropped = ConnectionResetError("reset")
    calls, waits = service(_http(503), urllib.error.URLError("refused"), dropped, b"data")
    assert _fetch() == b"data"
    assert len(calls) == 4 and waits == list(tap.RETRY_DELAYS)


def test_gives_up_after_the_last_delay(service) -> None:
    calls, _ = service(*[_http(503) for _ in range(9)])
    with pytest.raises(CatalogQueryError, match="HTTP 503: details"):
        _fetch()
    assert len(calls) == len(tap.RETRY_DELAYS) + 1


@pytest.mark.parametrize(
    ("failure", "error"), [(_http(400), CatalogQueryError), (TimeoutError(), CatalogTimeoutError)]
)
def test_rejected_queries_and_timeouts_are_not_retried(service, failure, error) -> None:
    calls, waits = service(failure)
    with pytest.raises(error):
        _fetch()
    assert len(calls) == 1 and not waits


def test_retry_after_is_respected_within_reason(service) -> None:
    _, waits = service(_http(429, **{"Retry-After": "30"}), b"data")
    assert _fetch() == b"data" and waits == [30.0]
    calls, waits = service(_http(503, **{"Retry-After": "3600"}))
    with pytest.raises(CatalogQueryError):
        _fetch()
    assert len(calls) == 1 and not waits
