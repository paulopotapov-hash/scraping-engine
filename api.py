"""
API REST (FastAPI) para submeter jobs de scraping e consultar resultados.

Jobs correm em background (BackgroundTasks do FastAPI); o cliente recebe um
job_id imediatamente e consulta o progresso via GET /jobs/{job_id}.
"""
from __future__ import annotations

import uuid

from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field

from scraper.engine import ScrapingEngine

app = FastAPI(title="Distributed Scraping Engine", version="1.0")

engine = ScrapingEngine(num_workers=10, requests_per_second_per_domain=2.0)


class ScrapeJobRequest(BaseModel):
    urls: list[str] = Field(..., min_length=1, max_length=1000)
    workers: int | None = Field(default=None, ge=1, le=50)
    rate_limit: float | None = Field(default=None, gt=0)


class ScrapeJobResponse(BaseModel):
    job_id: str
    status: str
    url_count: int


@app.post("/jobs", response_model=ScrapeJobResponse)
async def submit_job(request: ScrapeJobRequest, background_tasks: BackgroundTasks) -> ScrapeJobResponse:
    job_id = str(uuid.uuid4())
    job_engine = engine
    if request.workers or request.rate_limit:
        job_engine = ScrapingEngine(
            num_workers=request.workers or engine.num_workers,
            requests_per_second_per_domain=request.rate_limit or engine.rate_limiter.requests_per_second,
        )

    background_tasks.add_task(job_engine.run_job, request.urls, job_id)
    return ScrapeJobResponse(job_id=job_id, status="submitted", url_count=len(request.urls))


@app.get("/jobs/{job_id}")
async def get_job_status(job_id: str) -> dict:
    summary = await engine.get_summary(job_id)
    total = sum(summary.values())
    if total == 0:
        raise HTTPException(status_code=404, detail="Job não encontrado (ou ainda não tem resultados).")
    return {"job_id": job_id, "summary": summary, "total_processed": total}


@app.get("/jobs/{job_id}/results")
async def get_job_results(job_id: str) -> dict:
    results = await engine.store.get_job_results(job_id)
    if not results:
        raise HTTPException(status_code=404, detail="Job não encontrado (ou ainda não tem resultados).")
    return {"job_id": job_id, "results": results}


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
