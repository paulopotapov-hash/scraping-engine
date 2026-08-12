"""
Testes de integração do motor completo — orquestração de workers, cache,
rate limiting e persistência a trabalharem juntos, com um cliente HTTP falso.
"""
import pytest

from scraper.engine import ScrapingEngine
from scraper.fetcher import HttpResponse, RetryableError
from scraper.models import TaskStatus
from tests.fakes import ScriptedHttpClient

ROBOTS_TXT_DISALLOW_ADMIN = "User-agent: *\nDisallow: /admin/\n"


@pytest.mark.asyncio
async def test_processes_multiple_urls_concurrently(tmp_path):
    client = ScriptedHttpClient()
    urls = [f"http://site{i}.com" for i in range(5)]
    for url in urls:
        client.program(url, [HttpResponse(200, f"conteúdo de {url}")])

    engine = ScrapingEngine(
        num_workers=5,
        db_path=str(tmp_path / "results.sqlite3"),
        cache_path=str(tmp_path / "cache.sqlite3"),
        http_client=client,
        respect_robots_txt=False,
    )
    job_id, results = await engine.run_job(urls)

    assert len(results) == 5
    assert all(r.status == TaskStatus.SUCCESS for r in results)


@pytest.mark.asyncio
async def test_results_are_persisted_and_retrievable(tmp_path):
    client = ScriptedHttpClient()
    client.program("http://a.com", [HttpResponse(200, "ok")])

    engine = ScrapingEngine(
        num_workers=1,
        db_path=str(tmp_path / "results.sqlite3"),
        cache_path=str(tmp_path / "cache.sqlite3"),
        http_client=client,
        respect_robots_txt=False,
    )
    job_id, _ = await engine.run_job(["http://a.com"])

    summary = await engine.get_summary(job_id)
    assert summary["success"] == 1


@pytest.mark.asyncio
async def test_second_request_to_same_url_hits_cache(tmp_path):
    client = ScriptedHttpClient()
    client.program("http://a.com", [HttpResponse(200, "conteúdo único")])

    engine = ScrapingEngine(
        num_workers=1,
        db_path=str(tmp_path / "results.sqlite3"),
        cache_path=str(tmp_path / "cache.sqlite3"),
        http_client=client,
        respect_robots_txt=False,
    )
    job_id_1, results_1 = await engine.run_job(["http://a.com"])
    job_id_2, results_2 = await engine.run_job(["http://a.com"])  # 2ª vez: só 1 resposta programada

    assert results_1[0].status == TaskStatus.SUCCESS
    assert results_2[0].status == TaskStatus.CACHED
    assert results_2[0].content == "conteúdo único"
    assert len(client.call_log) == 1  # só houve UMA chamada HTTP real


@pytest.mark.asyncio
async def test_mixed_success_and_failure_results(tmp_path):
    client = ScriptedHttpClient()
    client.program("http://ok.com", [HttpResponse(200, "ok")])
    client.program("http://broken.com", [RetryableError("e1"), RetryableError("e2"), RetryableError("e3")])

    engine = ScrapingEngine(
        num_workers=2,
        max_retries=3,
        db_path=str(tmp_path / "results.sqlite3"),
        cache_path=str(tmp_path / "cache.sqlite3"),
        http_client=client,
        respect_robots_txt=False,
    )
    job_id, results = await engine.run_job(["http://ok.com", "http://broken.com"])

    statuses = {r.url: r.status for r in results}
    assert statuses["http://ok.com"] == TaskStatus.SUCCESS
    assert statuses["http://broken.com"] == TaskStatus.FAILED


@pytest.mark.asyncio
async def test_more_urls_than_workers_are_all_processed(tmp_path):
    client = ScriptedHttpClient()
    urls = [f"http://site{i}.com" for i in range(20)]
    for url in urls:
        client.program(url, [HttpResponse(200, "ok")])

    engine = ScrapingEngine(
        num_workers=3,  # menos workers do que URLs — força reutilização de workers
        db_path=str(tmp_path / "results.sqlite3"),
        cache_path=str(tmp_path / "cache.sqlite3"),
        http_client=client,
        respect_robots_txt=False,
    )
    job_id, results = await engine.run_job(urls)

    assert len(results) == 20
    assert all(r.status == TaskStatus.SUCCESS for r in results)


@pytest.mark.asyncio
async def test_engine_blocks_url_disallowed_by_robots_txt(tmp_path):
    client = ScriptedHttpClient()
    client.program("http://a.com/robots.txt", [HttpResponse(200, ROBOTS_TXT_DISALLOW_ADMIN)])
    # Nao programamos resposta para /admin/secret -- se o fetcher tentar
    # pedir, o teste falha com AssertionError do ScriptedHttpClient.

    engine = ScrapingEngine(
        num_workers=1,
        db_path=str(tmp_path / "results.sqlite3"),
        cache_path=str(tmp_path / "cache.sqlite3"),
        http_client=client,
        respect_robots_txt=True,
    )
    job_id, results = await engine.run_job(["http://a.com/admin/secret"])

    assert results[0].status == TaskStatus.FAILED
    assert "robots.txt" in results[0].error
