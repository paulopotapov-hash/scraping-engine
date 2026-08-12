"""CLI: python cli.py urls.txt --workers 20 --rate-limit 2 --output results.json"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

from scraper.engine import ScrapingEngine


def read_urls(path: str) -> list[str]:
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip() and not line.startswith("#")]


async def run(args: argparse.Namespace) -> None:
    urls = read_urls(args.urls_file)
    if not urls:
        print("Erro: ficheiro de URLs vazio.", file=sys.stderr)
        sys.exit(1)

    engine = ScrapingEngine(
        num_workers=args.workers,
        requests_per_second_per_domain=args.rate_limit,
        max_retries=args.max_retries,
        db_path=args.db_path,
        cache_path=args.cache_path,
    )

    print(f"A processar {len(urls)} URLs com {args.workers} workers "
          f"(limite de {args.rate_limit} req/s por dominio)...")

    job_id, results = await engine.run_job(urls)

    summary = await engine.get_summary(job_id)
    print(f"\nJob: {job_id}")
    print(f"Resumo: {summary}")

    if args.output:
        payload = [r.to_dict() for r in results]
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print(f"Resultados escritos em: {args.output}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Distributed Scraping Engine - processa uma lista de URLs concorrentemente.")
    parser.add_argument("urls_file", help="Ficheiro de texto com um URL por linha")
    parser.add_argument("--workers", type=int, default=10, help="Numero de workers concorrentes (default: 10)")
    parser.add_argument("--rate-limit", type=float, default=2.0, help="Pedidos por segundo, por dominio (default: 2.0)")
    parser.add_argument("--max-retries", type=int, default=3)
    parser.add_argument("--db-path", default="scrape_results.sqlite3")
    parser.add_argument("--cache-path", default="scrape_cache.sqlite3")
    parser.add_argument("--output", help="Ficheiro JSON de saida com os resultados detalhados")
    args = parser.parse_args()

    asyncio.run(run(args))


if __name__ == "__main__":
    main()
