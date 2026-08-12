"""Testes para a cache SQLite com TTL."""
import asyncio
import time

import pytest

from scraper.cache import ScrapeCache


@pytest.mark.asyncio
async def test_cache_miss_returns_none(tmp_path):
    cache = ScrapeCache(db_path=tmp_path / "c.sqlite3", ttl_seconds=60)
    assert await cache.get("http://a.com") is None


@pytest.mark.asyncio
async def test_cache_set_then_get_returns_same_payload(tmp_path):
    cache = ScrapeCache(db_path=tmp_path / "c.sqlite3", ttl_seconds=60)
    await cache.set("http://a.com", {"status_code": 200, "content": "olá"})
    result = await cache.get("http://a.com")
    assert result == {"status_code": 200, "content": "olá"}


@pytest.mark.asyncio
async def test_expired_entry_is_treated_as_miss(tmp_path):
    cache = ScrapeCache(db_path=tmp_path / "c.sqlite3", ttl_seconds=1)
    await cache.set("http://a.com", {"status_code": 200, "content": "x"})
    time.sleep(1.2)
    assert await cache.get("http://a.com") is None


@pytest.mark.asyncio
async def test_different_urls_are_cached_independently(tmp_path):
    cache = ScrapeCache(db_path=tmp_path / "c.sqlite3", ttl_seconds=60)
    await cache.set("http://a.com", {"status_code": 200, "content": "A"})
    await cache.set("http://b.com", {"status_code": 200, "content": "B"})
    assert (await cache.get("http://a.com"))["content"] == "A"
    assert (await cache.get("http://b.com"))["content"] == "B"


@pytest.mark.asyncio
async def test_overwriting_same_url_updates_payload(tmp_path):
    cache = ScrapeCache(db_path=tmp_path / "c.sqlite3", ttl_seconds=60)
    await cache.set("http://a.com", {"status_code": 200, "content": "v1"})
    await cache.set("http://a.com", {"status_code": 200, "content": "v2"})
    assert (await cache.get("http://a.com"))["content"] == "v2"
