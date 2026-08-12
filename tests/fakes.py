"""
Cliente HTTP falso, programável, partilhado por todos os testes.

Permite programar uma sequência de respostas/erros por URL, para testar
retries, backoff e tratamento de erros de forma 100% determinística — sem
qualquer chamada de rede real.
"""
from __future__ import annotations

from scraper.fetcher import HttpResponse, RetryableError


class ScriptedHttpClient:
    def __init__(self):
        # url -> lista de "respostas" a devolver em chamadas sucessivas (uma por get())
        self._scripts: dict[str, list] = {}
        self.call_log: list[str] = []

    def program(self, url: str, responses: list) -> None:
        """responses: lista de HttpResponse ou instâncias de exceção, na ordem em que
        devem ser devolvidas/levantadas em chamadas sucessivas a get() para este URL."""
        self._scripts[url] = list(responses)

    async def get(self, url: str, timeout: float) -> HttpResponse:
        self.call_log.append(url)
        script = self._scripts.get(url)
        if not script:
            raise AssertionError(f"Nenhuma resposta programada para {url}")
        next_item = script.pop(0)
        if isinstance(next_item, Exception):
            raise next_item
        return next_item
