"""
Rate limiter por domínio, com o algoritmo token bucket.

Cada domínio tem o seu próprio "balde" de tokens que se reabastece a uma taxa
configurável. Isto é o que separa um scraper educado de um que apanha bans:
podes ter 50 workers concorrentes, mas cada domínio individual nunca recebe
mais do que N pedidos por segundo, enquanto domínios diferentes continuam a
ser processados em paralelo sem se bloquearem uns aos outros.
"""
from __future__ import annotations

import asyncio
import time
from urllib.parse import urlparse


class _TokenBucket:
    def __init__(self, rate_per_second: float, burst: int):
        self.rate = rate_per_second
        self.capacity = burst
        self.tokens = float(burst)
        self.last_refill = time.monotonic()
        self.lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self.lock:
            while True:
                now = time.monotonic()
                elapsed = now - self.last_refill
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
                self.last_refill = now

                if self.tokens >= 1:
                    self.tokens -= 1
                    return

                wait_time = (1 - self.tokens) / self.rate
                await asyncio.sleep(wait_time)


class DomainRateLimiter:
    def __init__(self, requests_per_second: float = 1.0, burst: int = 3):
        self.requests_per_second = requests_per_second
        self.burst = burst
        self._buckets: dict[str, _TokenBucket] = {}
        self._buckets_lock = asyncio.Lock()

    @staticmethod
    def _domain(url: str) -> str:
        return urlparse(url).netloc.lower()

    async def acquire(self, url: str) -> None:
        domain = self._domain(url)
        async with self._buckets_lock:
            if domain not in self._buckets:
                self._buckets[domain] = _TokenBucket(self.requests_per_second, self.burst)
            bucket = self._buckets[domain]
        await bucket.acquire()

    def known_domains(self) -> list[str]:
        return list(self._buckets.keys())
