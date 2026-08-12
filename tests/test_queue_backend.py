"""Testes para a fila em memória."""
import pytest

from scraper.models import ScrapeTask
from scraper.queue_backend import InMemoryTaskQueue


@pytest.mark.asyncio
async def test_put_then_get_returns_same_task():
    queue = InMemoryTaskQueue()
    task = ScrapeTask(url="http://a.com", job_id="j1")
    await queue.put(task)
    result = await queue.get()
    assert result is task


@pytest.mark.asyncio
async def test_fifo_order_is_preserved():
    queue = InMemoryTaskQueue()
    await queue.put(ScrapeTask(url="http://1.com", job_id="j1"))
    await queue.put(ScrapeTask(url="http://2.com", job_id="j1"))
    first = await queue.get()
    second = await queue.get()
    assert first.url == "http://1.com"
    assert second.url == "http://2.com"


@pytest.mark.asyncio
async def test_sentinel_signals_end_of_queue():
    queue = InMemoryTaskQueue()
    await queue.put(ScrapeTask(url="http://a.com", job_id="j1"))
    await queue.put_sentinel()
    assert (await queue.get()) is not None
    assert (await queue.get()) is None


@pytest.mark.asyncio
async def test_qsize_reflects_pending_items():
    queue = InMemoryTaskQueue()
    assert await queue.qsize() == 0
    await queue.put(ScrapeTask(url="http://a.com", job_id="j1"))
    assert await queue.qsize() == 1
