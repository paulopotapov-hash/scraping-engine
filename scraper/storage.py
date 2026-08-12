"""Persistência de resultados por job, em SQLite (thread-safe via executor)."""
from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path

from scraper.models import ScrapeResult, TaskStatus


class ResultStore:
    def __init__(self, db_path: str | Path = "scrape_results.sqlite3"):
        self.db_path = str(db_path)
        self._init_db()

    def _init_db(self) -> None:
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                url TEXT NOT NULL,
                status TEXT NOT NULL,
                status_code INTEGER,
                content_length INTEGER,
                error TEXT,
                attempts INTEGER,
                duration_seconds REAL,
                fetched_at REAL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_job_id ON results (job_id)")
        conn.commit()
        conn.close()

    def _save_sync(self, job_id: str, result: ScrapeResult) -> None:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                """
                INSERT INTO results
                (job_id, url, status, status_code, content_length, error, attempts, duration_seconds, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    result.url,
                    result.status.value,
                    result.status_code,
                    len(result.content) if result.content else 0,
                    result.error,
                    result.attempts,
                    result.duration_seconds,
                    result.fetched_at,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def _get_job_results_sync(self, job_id: str) -> list[dict]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute("SELECT * FROM results WHERE job_id = ?", (job_id,)).fetchall()
        finally:
            conn.close()
        return [dict(row) for row in rows]

    def _get_job_summary_sync(self, job_id: str) -> dict:
        conn = sqlite3.connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT status, COUNT(*) FROM results WHERE job_id = ? GROUP BY status", (job_id,)
            ).fetchall()
        finally:
            conn.close()
        summary = {status.value: 0 for status in TaskStatus}
        for status, count in rows:
            summary[status] = count
        return summary

    async def save(self, job_id: str, result: ScrapeResult) -> None:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._save_sync, job_id, result)

    async def get_job_results(self, job_id: str) -> list[dict]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._get_job_results_sync, job_id)

    async def get_job_summary(self, job_id: str) -> dict:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._get_job_summary_sync, job_id)
