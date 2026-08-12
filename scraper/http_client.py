"""Implementação real do HttpClient, usando aiohttp. Traduz erros de rede/timeout
em RetryableError, que é o único tipo de erro que o Fetcher trata como "tenta outra vez"."""
from __future__ import annotations

import aiohttp

from scraper.fetcher import HttpResponse, RetryableError

DEFAULT_USER_AGENT = "distributed-scraping-engine/1.0 (+https://github.com/)"


class AiohttpClient:
    def __init__(self, user_agent: str = DEFAULT_USER_AGENT):
        self.user_agent = user_agent

    async def get(self, url: str, timeout: float) -> HttpResponse:
        try:
            async with aiohttp.ClientSession(
                headers={"User-Agent": self.user_agent},
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as session:
                async with session.get(url) as response:
                    text = await response.text(errors="replace")
                    return HttpResponse(status_code=response.status, text=text)
        except aiohttp.ClientConnectionError as e:
            raise RetryableError(f"Erro de conexão: {e}") from e
        except TimeoutError as e:
            raise RetryableError(f"Timeout após {timeout}s") from e
        except aiohttp.ClientError as e:
            raise RetryableError(f"Erro HTTP: {e}") from e
