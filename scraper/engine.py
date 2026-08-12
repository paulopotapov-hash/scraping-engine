"""
Motor principal: dado um conjunto de URLs, distribui-os por N workers
concorrentes (cada um uma coroutine asyncio), com cache, rate limiting por
domínio e persistência automática de resultados.

Este é o ponto de entrada de alto nível — quem usa a biblioteca só precisa
de chamar `run_job`.
"""
from __future__ import annotations

import asyncio
import uuid

from scraper.cache import ScrapeCache
from scraper.fetcher import Fetcher
from scraper.http_client import AiohttpClient
from scraper.models import ScrapeResult, ScrapeTask
from scraper.queue_backend import InMemoryTaskQueue
from scraper.rate_limiter import DomainRateLimiter
from scraper.robots import RobotsChecker
from scraper.storage import ResultStore
from scraper.worker import worker_loop

DEFAULT_USER_AGENT = "distributed-scraping-engine/1.0"


class ScrapingEngine:
    def __init__(
        self,
        num_workers: int = 10,
        requests_per_second_per_domain: float = 2.0,
        cache_ttl_seconds: int = 3600,
        max_retries: int = 3,
        db_path: str = "scrape_results.sqlite3",
        cache_path: str = "scrape_cache.sqlite3",
        http_client: object | None = None,
        respect_robots_txt: bool = True,
        user_agent: str = DEFAULT_USER_AGENT,
    ):
        self.num_workers = num_workers
        self.max_retries = max_retries
        self.rate_limiter = DomainRateLimiter(requests_per_second=requests_per_second_per_domain)
        self.cache = ScrapeCache(db_path=cache_path, ttl_seconds=cache_ttl_seconds)
        self.store = ResultStore(db_path=db_path)
        client = http_client or AiohttpClient(user_agent=user_agent)
        self.fetcher = Fetcher(http_client=client)
        self.robots_checker = RobotsChecker(client, user_agent=user_agent) if respect_robots_txt else None

    async def run_job(self, urls: list[str], job_id: str | None = None) -> tuple[str, list[ScrapeResult]]:
        job_id = job_id or str(uuid.uuid4())
        queue = InMemoryTaskQueue()

        for url in urls:
            await queue.put(ScrapeTask(url=url, job_id=job_id, max_retries=self.max_retries))
        for _ in range(self.num_workers):
            await queue.put_sentinel()

        worker_tasks = [
            worker_loop(i, queue, self.fetcher, self.rate_limiter, self.cache, self.store, self.robots_checker)
            for i in range(self.num_workers)
        ]
        results_per_worker = await asyncio.gather(*worker_tasks)

        all_results = [r for worker_results in results_per_worker for r in worker_results]
        return job_id, all_results

    async def get_summary(self, job_id: str) -> dict:
        return await self.store.get_job_summary(job_id)
