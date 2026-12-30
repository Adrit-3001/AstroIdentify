from __future__ import annotations

import pytest

from astroidentify.web.limits import ClientLimits, client_key, parse_networks
from astroidentify.web.validation import UploadRejected

PROXY = parse_networks("127.0.0.1, 172.16.0.0/12")


@pytest.mark.parametrize(
    ("peer", "forwarded", "trusted", "expected"),
    [
        ("203.0.113.5", None, (), "203.0.113.5"),
        ("203.0.113.5", "198.51.100.1", (), "203.0.113.5"),  # no trusted proxy
        ("203.0.113.5", "198.51.100.1", PROXY, "203.0.113.5"),  # not from the proxy
        ("127.0.0.1", "198.51.100.1", PROXY, "198.51.100.1"),
        ("127.0.0.1", "1.2.3.4, 198.51.100.1", PROXY, "198.51.100.1"),  # spoofed left entry
        ("127.0.0.1", "1.2.3.4, 198.51.100.1, 172.18.0.4", PROXY, "198.51.100.1"),
        ("127.0.0.1", "1.2.3.4, nonsense", PROXY, "127.0.0.1"),
        ("127.0.0.1", None, PROXY, "127.0.0.1"),
        ("::ffff:127.0.0.1", "198.51.100.1", PROXY, "198.51.100.1"),
        ("2001:db8:1:2:aaaa::1", None, (), "2001:db8:1:2::/64"),
    ],
)
def test_client_key(peer, forwarded, trusted, expected):
    assert client_key(peer, forwarded, trusted) == expected


def test_unfinished_jobs_are_limited_per_client():
    limits = ClientLimits(max_jobs=2, uploads_per_hour=100)
    limits.admit("a")
    limits.admit("a")
    with pytest.raises(UploadRejected) as info:
        limits.admit("a")
    assert info.value.status == 429
    limits.admit("b")
    limits.release("a")
    limits.admit("a")


def test_hourly_limit_resets_and_old_clients_are_forgotten():
    now = [0.0]
    limits = ClientLimits(max_jobs=9, uploads_per_hour=2, clock=lambda: now[0])
    for _ in range(2):
        limits.admit("a")
        limits.release("a")
    with pytest.raises(UploadRejected, match="2 uploads per hour") as info:
        limits.admit("a")
    assert info.value.status == 429
    now[0] = 3601.0
    limits.admit("b")
    assert list(limits._recent) == ["b"]
    limits.admit("a")
