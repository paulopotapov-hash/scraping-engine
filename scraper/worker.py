"""
Worker: consome tarefas da fila, uma de cada vez, respeitando sempre:
  1. Cache — se já temos uma resposta válida para este URL, poupa o pedido.
  2. Rate limit por domínio — mesmo com N workers concorrentes, um único
     domínio nunca é bombardeado acima do limite configurado.
Cada worker é uma coroutine independente; o paralelismo real vem de correr
vários workers em simultâneo via asyncio.gather no engine.
"""
from __future__ import annotations

from scraper.cache import ScrapeCache
from scraper.fetcher import Fetcher
from scraper.models import ScrapeResult, TaskStatus
from scraper.queue_backend import InMemoryTaskQueue
from scraper.rate_limiter import DomainRateLimiter
from scraper.robots import RobotsChecker
from scraper.storage import ResultStore


async def worker_loop(
    worker_id: int,
    queue: InMemoryTaskQueue,
    fetcher: Fetcher,
    rate_limiter: DomainRateLimiter,
    cache: ScrapeCache,
    store: ResultStore,
    robots_checker: RobotsChecker | None = None,
) -> list[ScrapeResult]:
    """Corre até receber o sentinela (None) da fila. Devolve os resultados processados
    por este worker (útil sobretudo em testes e no modo InMemory de execução única)."""
    results: list[ScrapeResult] = []

    while True:
        task = await queue.get()
        if task is None:
            break

        if robots_checker is not None and not await robots_checker.can_fetch(task.url):
            result = ScrapeResult(
                url=task.url,
                status=TaskStatus.FAILED,
                error="Bloqueado por robots.txt",
                attempts=0,
            )
            await store.save(task.job_id, result)
            results.append(result)
            continue

        cached = await cache.get(task.url)
        if cached is not None:
            result = ScrapeResult(
                url=task.url,
                status=TaskStatus.CACHED,
                status_code=cached.get("status_code"),
                content=cached.get("content"),
                attempts=0,
            )
        else:
            await rate_limiter.acquire(task.url)
            result = await fetcher.fetch(task)
            if result.status == TaskStatus.SUCCESS:
                await cache.set(task.url, {"status_code": result.status_code, "content": result.content})

        await store.save(task.job_id, result)
        results.append(result)

    return results
