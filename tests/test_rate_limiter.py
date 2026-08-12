"""Testes para o rate limiter por domínio."""
import asyncio
import time

import pytest

from scraper.rate_limiter import DomainRateLimiter


@pytest.mark.asyncio
async def test_allows_burst_up_to_capacity_immediately():
    limiter = DomainRateLimiter(requests_per_second=1.0, burst=3)
    start = time.monotonic()
    for _ in range(3):
        await limiter.acquire("http://a.com/page")
    elapsed = time.monotonic() - start
    assert elapsed < 0.1  # os 3 primeiros pedidos (dentro do burst) não esperam


@pytest.mark.asyncio
async def test_throttles_beyond_burst_capacity():
    limiter = DomainRateLimiter(requests_per_second=10.0, burst=1)
    start = time.monotonic()
    await limiter.acquire("http://a.com/page")  # consome o único token do burst
    await limiter.acquire("http://a.com/page")  # tem de esperar ~0.1s (1/10 req/s)
    elapsed = time.monotonic() - start
    assert elapsed >= 0.08


@pytest.mark.asyncio
async def test_different_domains_are_rate_limited_independently():
    limiter = DomainRateLimiter(requests_per_second=1.0, burst=1)
    start = time.monotonic()
    await limiter.acquire("http://a.com/page")
    await limiter.acquire("http://b.com/page")  # domínio diferente, não deve esperar pelo de a.com
    elapsed = time.monotonic() - start
    assert elapsed < 0.1


@pytest.mark.asyncio
async def test_same_path_different_query_string_same_domain():
    limiter = DomainRateLimiter(requests_per_second=1.0, burst=5)
    await limiter.acquire("http://a.com/page?x=1")
    await limiter.acquire("http://a.com/page?x=2")
    assert limiter.known_domains() == ["a.com"]
