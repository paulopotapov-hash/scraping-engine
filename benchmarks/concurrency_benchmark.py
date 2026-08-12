"""
Benchmark: prova que domínios diferentes são processados em paralelo,
medindo tempo real (não simulado).

Correr: python benchmarks/concurrency_benchmark.py
"""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scraper.engine import ScrapingEngine
from scraper.fetcher import HttpResponse

DB_PATH = "/tmp/bench_concurrency_results.sqlite3"
CACHE_PATH = "/tmp/bench_concurrency_cache.sqlite3"


class SlowFakeClient:
    """Simula um servidor lento (latência fixa por pedido), para isolar o
    efeito da concorrência do motor da latência real de rede."""

    def __init__(self, latency_seconds: float = 0.3):
        self.latency_seconds = latency_seconds
        self.call_log: list[str] = []

    async def get(self, url: str, timeout: float) -> HttpResponse:
        self.call_log.append(url)
        await asyncio.sleep(self.latency_seconds)
        return HttpResponse(200, f"conteúdo de {url}")


async def main() -> None:
    for path in (DB_PATH, CACHE_PATH):
        Path(path).unlink(missing_ok=True)

    num_urls = 10
    latency = 0.3

    client = SlowFakeClient(latency_seconds=latency)
    urls = [f"http://site{i}.com" for i in range(num_urls)]

    engine = ScrapingEngine(
        num_workers=num_urls,
        db_path=DB_PATH,
        cache_path=CACHE_PATH,
        http_client=client,
        respect_robots_txt=False,
    )

    start = time.monotonic()
    job_id, results = await engine.run_job(urls)
    elapsed = time.monotonic() - start

    sequential_estimate = num_urls * latency
    successes = sum(1 for r in results if r.status.value == "success")

    print(f"{num_urls} URLs, cada uma com {latency}s de latência simulada, {num_urls} workers concorrentes")
    print(f"Tempo total medido: {elapsed:.2f}s")
    print(f"Estimativa sequencial: ~{sequential_estimate:.2f}s")
    print(f"Speedup: {sequential_estimate / elapsed:.1f}x")
    print(f"Sucessos: {successes}/{num_urls}")


if __name__ == "__main__":
    asyncio.run(main())
