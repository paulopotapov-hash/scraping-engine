"""
Verificação de robots.txt — um scraper responsável respeita as regras que os
sites publicam sobre o que pode ou não ser acedido por bots. O robots.txt de
cada domínio é obtido uma vez e reutilizado em memória (não é pedido a cada
URL). Usa a mesma interface HttpClient do resto do motor, para poder ser
testado com o mesmo cliente falso, sem rede real.
"""
from __future__ import annotations

import asyncio
import urllib.robotparser
from urllib.parse import urlparse

from scraper.fetcher import HttpClient


class RobotsChecker:
    def __init__(self, http_client: HttpClient, user_agent: str, timeout_seconds: float = 5.0):
        self.http_client = http_client
        self.user_agent = user_agent
        self.timeout_seconds = timeout_seconds
        self._parsers: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def _robots_url(url: str) -> str:
        parsed = urlparse(url)
        return f"{parsed.scheme}://{parsed.netloc}/robots.txt"

    async def _get_parser(self, url: str) -> urllib.robotparser.RobotFileParser:
        domain = urlparse(url).netloc
        async with self._lock:
            if domain in self._parsers:
                return self._parsers[domain]

            parser = urllib.robotparser.RobotFileParser()
            try:
                response = await self.http_client.get(self._robots_url(url), timeout=self.timeout_seconds)
                if response.status_code == 200:
                    parser.parse(response.text.splitlines())
                else:
                    # sem robots.txt (404, etc.) — permite tudo por omissão
                    parser.parse([])
            except Exception:
                # falha de rede a obter robots.txt — permite por omissão em vez de bloquear tudo
                parser.parse([])

            self._parsers[domain] = parser
            return parser

    async def can_fetch(self, url: str) -> bool:
        parser = await self._get_parser(url)
        return parser.can_fetch(self.user_agent, url)
