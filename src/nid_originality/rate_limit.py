"""Counts requests per minute, in memory. Each process of the service counts on its own."""

import ipaddress
import math
from collections import Counter
from collections.abc import Callable

WINDOW_SECONDS = 60


class RateLimited(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__(retry_after)
        self.retry_after = retry_after


class RateLimit:
    def __init__(self, per_minute: int, clock: Callable[[], float]) -> None:
        self._per_minute = per_minute
        self._clock = clock
        self._window = 0
        self._counts: Counter[str] = Counter()

    def count(self, who: str) -> None:
        """Raises RateLimited once `who` has used up the current minute."""
        now = self._clock()
        window = int(now // WINDOW_SECONDS)
        if window != self._window:
            self._window = window
            self._counts.clear()  # so that old callers do not pile up
        if self._counts[who] >= self._per_minute:
            raise RateLimited(math.ceil((window + 1) * WINDOW_SECONDS - now))
        self._counts[who] += 1


def network(host: str) -> str:
    """The address to count. One IPv6 subscriber holds a whole /64 network."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    if isinstance(address, ipaddress.IPv4Address):
        return str(address)
    if address.ipv4_mapped:
        return str(address.ipv4_mapped)
    return str(ipaddress.ip_network((address, 64), strict=False))
