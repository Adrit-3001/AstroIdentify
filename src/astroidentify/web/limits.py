"""Per-visitor limits, so one visitor can't block the site for everyone.

A visitor is a network address: the connection's own address, or, only when the connection
comes from a trusted reverse proxy, the address that proxy reported in ``X-Forwarded-For``.
Everything is in memory; a restart forgets it.
"""

from __future__ import annotations

import ipaddress
import threading
import time
from collections import Counter, deque
from collections.abc import Callable

from astroidentify.web.validation import UploadRejected

Network = ipaddress.IPv4Network | ipaddress.IPv6Network
_HOUR = 3600.0


def parse_networks(text: str) -> tuple[Network, ...]:
    """Comma-separated addresses or networks (``127.0.0.1, 172.16.0.0/12``).

    Raises:
        ValueError: an entry is not an address or network.
    """
    return tuple(ipaddress.ip_network(part.strip()) for part in text.split(",") if part.strip())


def client_key(peer: str, forwarded_for: str | None, trusted: tuple[Network, ...]) -> str:
    """The visitor's address, as a key for the limits.

    ``X-Forwarded-For`` is read from the right, skipping trusted proxies: entries further left
    are whatever the visitor sent, so they are never used. IPv6 visitors are grouped by /64,
    because one connection normally has a whole /64 of addresses.
    """
    address = _parse(peer)
    if address is None:
        return peer
    hops = [h.strip() for h in (forwarded_for or "").split(",") if h.strip()]
    while hops and any(address in network for network in trusted):
        hop = _parse(hops.pop())
        if hop is None:
            break
        address = hop
    if address.version == 6:
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


def _parse(text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


class ClientLimits:
    """Counts each visitor's unfinished jobs and recent uploads.

    ``admit`` reserves a place before the upload is read; every admitted upload must end in
    exactly one ``release``: when it is refused, or when its job finishes.
    """

    def __init__(
        self, max_jobs: int, uploads_per_hour: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.max_jobs = max_jobs
        self.uploads_per_hour = uploads_per_hour
        self._clock = clock
        self._lock = threading.Lock()
        self._active: Counter[str] = Counter()
        self._recent: dict[str, deque[float]] = {}

    def admit(self, client: str) -> None:
        """Reserve a place for one upload.

        Raises:
            UploadRejected: the visitor is at a limit (HTTP 429).
        """
        with self._lock:
            now = self._clock()
            self._forget_before(now - _HOUR)
            if self._active[client] >= self.max_jobs:
                raise UploadRejected(
                    f"You already have {self._active[client]} "
                    f"{'image' if self._active[client] == 1 else 'images'} being analyzed or "
                    "waiting. Please wait for one to finish, then try again.",
                    status=429,
                )
            recent = self._recent.setdefault(client, deque())
            if len(recent) >= self.uploads_per_hour:
                minutes = max(1, round((recent[0] + _HOUR - now) / 60))
                raise UploadRejected(
                    f"You've reached the limit of {self.uploads_per_hour} uploads per hour. "
                    f"Please try again in about {minutes} min.",
                    status=429,
                )
            recent.append(now)
            self._active[client] += 1

    def release(self, client: str) -> None:
        with self._lock:
            self._active[client] -= 1
            if self._active[client] <= 0:
                del self._active[client]

    def _forget_before(self, cutoff: float) -> None:
        for client in list(self._recent):
            recent = self._recent[client]
            while recent and recent[0] <= cutoff:
                recent.popleft()
            if not recent:
                del self._recent[client]
