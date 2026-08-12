"""
Cache persistente em SQLite, com TTL. Evita rebuscar o mesmo URL entre
execuções (útil quando se relança um job depois de uma falha parcial) e
poupa carga nos sites-alvo. As operações de disco correm num thread separado
via run_in_executor, para nunca bloquear o event loop do asyncio.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import time
from pathlib import Path


class ScrapeCache:
    def __init__(self, db_path: str | Path = "scrape_cache.sqlite3", ttl_seconds: int = 3600):
        self.db_path = str(db_path)
        self.ttl_seconds = ttl_seconds
        self._init_db()

    def _init_db(self) -> None:
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cache (
                url_hash TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                payload TEXT NOT NULL,
                cached_at REAL NOT NULL
            )
            """
        )
        conn.commit()
        conn.close()

    @staticmethod
    def _key(url: str) -> str:
        return hashlib.sha256(url.encode("utf-8")).hexdigest()

    def _get_sync(self, url: str) -> dict | None:
        conn = sqlite3.connect(self.db_path)
        try:
            row = conn.execute(
                "SELECT payload, cached_at FROM cache WHERE url_hash = ?", (self._key(url),)
            ).fetchone()
        finally:
            conn.close()

        if row is None:
            return None
        payload, cached_at = row
        if time.time() - cached_at > self.ttl_seconds:
            return None
        return json.loads(payload)

    def _set_sync(self, url: str, payload: dict) -> None:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                "INSERT OR REPLACE INTO cache (url_hash, url, payload, cached_at) VALUES (?, ?, ?, ?)",
                (self._key(url), url, json.dumps(payload), time.time()),
            )
            conn.commit()
        finally:
            conn.close()

    async def get(self, url: str) -> dict | None:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._get_sync, url)

    async def set(self, url: str, payload: dict) -> None:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._set_sync, url, payload)
