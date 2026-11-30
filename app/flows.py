"""Prefect pipeline: ingest -> embed -> recommend, with task retries and a cron schedule.

    python -m app.flows            # run once now
    python -m app.flows --serve    # serve a deployment on a cron schedule (NEXUSIQ_CRON, default 07:00 daily)
"""
import os
import sys

from prefect import flow, task

from .db import SessionLocal, init_db
from .ingestion.pipeline import ingest_csv
from .prioritization import daily_recommendations
from .search import refresh_embeddings

DEFAULT_CRON = "0 7 * * *"


def _ingest_file(path: str) -> dict:
    with SessionLocal() as db:
        with open(path, "rb") as f:
            return ingest_csv(db, f.read(), source="csv")


@task(retries=3, retry_delay_seconds=[5, 30, 120])
def ingest(path: str) -> dict:
    return _ingest_file(path)


@task
def embed() -> int:
    with SessionLocal() as db:
        return refresh_embeddings(db)


@task
def recommend() -> list[dict]:
    with SessionLocal() as db:
        return daily_recommendations(db)


@flow(name="nexusiq-daily", log_prints=True)
def daily(path: str = "data/sample_companies.csv"):
    init_db()
    result = ingest(path)
    embedded = embed()
    recs = recommend()
    print(f"ingested={result} embedded={embedded} recommendations={len(recs)}")
    return recs


def schedule(cron: str | None = None):
    """The deployment definition used by `--serve` (exposed so it can be tested)."""
    return daily.to_deployment(name="nexusiq-daily", cron=cron or os.getenv("NEXUSIQ_CRON", DEFAULT_CRON))


if __name__ == "__main__":
    if "--serve" in sys.argv:
        from prefect import serve

        serve(schedule())
    else:
        daily()
