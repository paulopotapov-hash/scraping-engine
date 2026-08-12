"""
Fetcher HTTP com retries e backoff exponencial + jitter.

O cliente HTTP é injetado (Protocol), não instanciado diretamente — isto é o
que permite testar toda a lógica de retry/backoff/erros com um cliente falso
determinístico, sem fazer pedidos de rede reais nos testes (mais rápido, sem
flakiness, e corre em qualquer ambiente sem sair para a internet).
"""
from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass
from typing import Protocol

from scraper.models import ScrapeResult, ScrapeTask, TaskStatus


@dataclass
class HttpResponse:
    status_code: int
    text: str


class RetryableError(Exception):
    """Erro que justifica nova tentativa (timeout, erro 5xx, erro de conexão)."""


class HttpClient(Protocol):
    async def get(self, url: str, timeout: float) -> HttpResponse: ...


class Fetcher:
    def __init__(
        self,
        http_client: HttpClient,
        base_backoff_seconds: float = 0.5,
        max_backoff_seconds: float = 30.0,
        timeout_seconds: float = 15.0,
    ):
        self.http_client = http_client
        self.base_backoff_seconds = base_backoff_seconds
        self.max_backoff_seconds = max_backoff_seconds
        self.timeout_seconds = timeout_seconds

    def _backoff_delay(self, attempt: int) -> float:
        delay = min(self.max_backoff_seconds, self.base_backoff_seconds * (2 ** (attempt - 1)))
        jitter = random.uniform(0, delay * 0.25)
        return delay + jitter

    async def fetch(self, task: ScrapeTask) -> ScrapeResult:
        start = time.monotonic()
        last_error: str | None = None

        for attempt in range(1, task.max_retries + 1):
            try:
                response = await self.http_client.get(task.url, timeout=self.timeout_seconds)
            except RetryableError as e:
                last_error = str(e)
            except Exception as e:
                # Erro não retryable (ex: URL inválido) — falha imediatamente
                return ScrapeResult(
                    url=task.url,
                    status=TaskStatus.FAILED,
                    error=str(e),
                    attempts=attempt,
                    duration_seconds=time.monotonic() - start,
                )
            else:
                if response.status_code >= 500:
                    last_error = f"HTTP {response.status_code}"
                elif response.status_code >= 400:
                    # Erro do cliente (404, 403, etc.) — não vale a pena repetir
                    return ScrapeResult(
                        url=task.url,
                        status=TaskStatus.FAILED,
                        status_code=response.status_code,
                        error=f"HTTP {response.status_code}",
                        attempts=attempt,
                        duration_seconds=time.monotonic() - start,
                    )
                else:
                    return ScrapeResult(
                        url=task.url,
                        status=TaskStatus.SUCCESS,
                        status_code=response.status_code,
                        content=response.text,
                        attempts=attempt,
                        duration_seconds=time.monotonic() - start,
                    )

            if attempt < task.max_retries:
                await asyncio.sleep(self._backoff_delay(attempt))

        return ScrapeResult(
            url=task.url,
            status=TaskStatus.FAILED,
            error=last_error or "Número máximo de tentativas excedido",
            attempts=task.max_retries,
            duration_seconds=time.monotonic() - start,
        )
