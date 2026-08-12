"""Testes para o Fetcher — retries, backoff, e classificação de erros."""
import pytest

from scraper.fetcher import Fetcher, HttpResponse, RetryableError
from scraper.models import ScrapeTask, TaskStatus
from tests.fakes import ScriptedHttpClient


@pytest.mark.asyncio
async def test_succeeds_on_first_try():
    client = ScriptedHttpClient()
    client.program("http://a.com", [HttpResponse(200, "conteúdo ok")])
    fetcher = Fetcher(http_client=client, base_backoff_seconds=0.01)

    result = await fetcher.fetch(ScrapeTask(url="http://a.com", job_id="j1"))

    assert result.status == TaskStatus.SUCCESS
    assert result.content == "conteúdo ok"
    assert result.attempts == 1


@pytest.mark.asyncio
async def test_retries_on_connection_error_then_succeeds():
    client = ScriptedHttpClient()
    client.program(
        "http://a.com",
        [RetryableError("timeout"), RetryableError("timeout"), HttpResponse(200, "ok ao 3º")],
    )
    fetcher = Fetcher(http_client=client, base_backoff_seconds=0.01)

    result = await fetcher.fetch(ScrapeTask(url="http://a.com", job_id="j1", max_retries=3))

    assert result.status == TaskStatus.SUCCESS
    assert result.attempts == 3
    assert len(client.call_log) == 3


@pytest.mark.asyncio
async def test_fails_after_exhausting_retries():
    client = ScriptedHttpClient()
    client.program("http://a.com", [RetryableError("t1"), RetryableError("t2"), RetryableError("t3")])
    fetcher = Fetcher(http_client=client, base_backoff_seconds=0.01)

    result = await fetcher.fetch(ScrapeTask(url="http://a.com", job_id="j1", max_retries=3))

    assert result.status == TaskStatus.FAILED
    assert result.attempts == 3


@pytest.mark.asyncio
async def test_retries_on_5xx_response():
    client = ScriptedHttpClient()
    client.program("http://a.com", [HttpResponse(503, "unavailable"), HttpResponse(200, "recovered")])
    fetcher = Fetcher(http_client=client, base_backoff_seconds=0.01)

    result = await fetcher.fetch(ScrapeTask(url="http://a.com", job_id="j1", max_retries=3))

    assert result.status == TaskStatus.SUCCESS
    assert result.attempts == 2


@pytest.mark.asyncio
async def test_does_not_retry_on_404():
    client = ScriptedHttpClient()
    client.program("http://a.com", [HttpResponse(404, "not found")])
    fetcher = Fetcher(http_client=client, base_backoff_seconds=0.01)

    result = await fetcher.fetch(ScrapeTask(url="http://a.com", job_id="j1", max_retries=3))

    assert result.status == TaskStatus.FAILED
    assert result.status_code == 404
    assert result.attempts == 1  # não gastou retries num erro do cliente
    assert len(client.call_log) == 1


@pytest.mark.asyncio
async def test_backoff_delay_grows_exponentially():
    fetcher = Fetcher(http_client=ScriptedHttpClient(), base_backoff_seconds=1.0, max_backoff_seconds=100.0)
    delay1 = fetcher._backoff_delay(1)
    delay2 = fetcher._backoff_delay(2)
    delay3 = fetcher._backoff_delay(3)
    # cada delay é pelo menos o dobro do anterior (menos a margem de jitter máxima de 25%)
    assert delay2 >= delay1 * 1.5
    assert delay3 >= delay2 * 1.5


@pytest.mark.asyncio
async def test_backoff_delay_is_capped():
    fetcher = Fetcher(http_client=ScriptedHttpClient(), base_backoff_seconds=10.0, max_backoff_seconds=15.0)
    delay = fetcher._backoff_delay(10)  # seria enorme sem cap
    assert delay <= 15.0 * 1.25  # cap + margem máxima de jitter
