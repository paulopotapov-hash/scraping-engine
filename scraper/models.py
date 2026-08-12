"""Modelos de dados partilhados por todo o motor de scraping."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum


class TaskStatus(str, Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    CACHED = "cached"


@dataclass
class ScrapeTask:
    url: str
    job_id: str
    max_retries: int = 3


@dataclass
class ScrapeResult:
    url: str
    status: TaskStatus
    status_code: int | None = None
    content: str | None = None
    error: str | None = None
    attempts: int = 0
    duration_seconds: float = 0.0
    fetched_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "status": self.status.value,
            "status_code": self.status_code,
            "content_length": len(self.content) if self.content else 0,
            "error": self.error,
            "attempts": self.attempts,
            "duration_seconds": round(self.duration_seconds, 3),
            "fetched_at": self.fetched_at,
        }
