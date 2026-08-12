"""
Benchmark: prova que o rate limiter por domínio atrasa mesmo pedidos ao
mesmo domínio, sob carga concorrente real.

Correr: python benchmarks/rate_limit_benchmark.py
"""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scraper.engine import ScrapingEngine
from scraper.fetcher import HttpResponse

DB_PATH = "/tmp/bench_ratelimit_results.sqlite3"
CACHE_PATH = "/tmp/bench_ratelimit_cache.sqlite3"


class InstantFakeClient:
    """Sem latência simulada — isola o efeito do rate limiter de qualquer
    outro fator de tempo."""

    async def get(self, url: str, timeout: float) -> HttpResponse:
        return HttpResponse(200, "ok")


async def main() -> None:
    for path in (DB_PATH, CACHE_PATH):
        Path(path).unlink(missing_ok=True)

    num_urls = 20
    rate_limit = 5.0  # pedidos por segundo, por domínio

    client = InstantFakeClient()
    # todos os URLs no MESMO domínio, de propósito
    urls = [f"http://mesmosite.com/page{i}" for i in range(num_urls)]

    engine = ScrapingEngine(
        num_workers=num_urls,  # mais workers do que o rate limit permite explorar de imediato
        requests_per_second_per_domain=rate_limit,
        db_path=DB_PATH,
        cache_path=CACHE_PATH,
        http_client=client,
        respect_robots_txt=False,
    )

    start = time.monotonic()
    job_id, results = await engine.run_job(urls)
    elapsed = time.monotonic() - start

    burst_capacity = 3  # default do DomainRateLimiter
    throttled_requests = max(0, num_urls - burst_capacity)
    expected_minimum = throttled_requests / rate_limit
    successes = sum(1 for r in results if r.status.value == "success")

    print(f"{num_urls} pedidos ao MESMO domínio, limite configurado: {rate_limit} req/s (burst: {burst_capacity})")
    print(f"Tempo total medido: {elapsed:.2f}s")
    print(f"Mínimo esperado pelo rate limit ({num_urls - burst_capacity} pedidos throttled / {rate_limit} req/s): ~{expected_minimum:.2f}s")
    print(f"Sucessos: {successes}/{num_urls}")
    print()
    print("PASSOU" if elapsed >= expected_minimum * 0.9 else "FALHOU — o rate limiter não está a atrasar como esperado")


if __name__ == "__main__":
    asyncio.run(main())
