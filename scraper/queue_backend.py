"""
Fila de tarefas plugável, via uma interface comum.

InMemoryTaskQueue: para um único processo — mais simples, zero dependências,
usada por omissão e nos testes.

RedisTaskQueue: a mesma interface, mas apoiada em Redis — isto é o que
transforma o motor de "concorrente num processo" em "distribuível entre
vários processos ou máquinas": vários workers, em vários hosts, podem
consumir da mesma fila Redis sem qualquer alteração ao código do worker.
Import do redis é opcional — só é necessário se esta classe for usada.
"""
from __future__ import annotations

import asyncio
import json
from typing import Protocol

from scraper.models import ScrapeTask


class TaskQueue(Protocol):
    async def put(self, task: ScrapeTask) -> None: ...
    async def get(self) -> ScrapeTask | None:
        """Devolve None quando a fila está definitivamente vazia (sentinela de fim)."""
    async def qsize(self) -> int: ...


class InMemoryTaskQueue:
    def __init__(self):
        self._queue: asyncio.Queue = asyncio.Queue()

    async def put(self, task: ScrapeTask) -> None:
        await self._queue.put(task)

    async def put_sentinel(self) -> None:
        await self._queue.put(None)

    async def get(self) -> ScrapeTask | None:
        return await self._queue.get()

    async def qsize(self) -> int:
        return self._queue.qsize()


class RedisTaskQueue:
    """Fila distribuída apoiada em Redis (lista, com BLPOP para bloquear até haver trabalho)."""

    def __init__(self, redis_url: str, queue_key: str = "scraping_engine:tasks", block_timeout: int = 5):
        import redis.asyncio as aioredis  # import tardio: só exige o pacote 'redis' se esta classe for usada

        self._redis = aioredis.from_url(redis_url, decode_responses=True)
        self.queue_key = queue_key
        self.block_timeout = block_timeout

    async def put(self, task: ScrapeTask) -> None:
        payload = json.dumps({"url": task.url, "job_id": task.job_id, "max_retries": task.max_retries})
        await self._redis.rpush(self.queue_key, payload)

    async def get(self) -> ScrapeTask | None:
        result = await self._redis.blpop(self.queue_key, timeout=self.block_timeout)
        if result is None:
            return None
        _, payload = result
        data = json.loads(payload)
        return ScrapeTask(url=data["url"], job_id=data["job_id"], max_retries=data["max_retries"])

    async def qsize(self) -> int:
        return await self._redis.llen(self.queue_key)
