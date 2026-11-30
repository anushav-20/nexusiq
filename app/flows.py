"""Prefect pipeline: ingest -> score -> recommend. Run with `python -m app.flows`."""
from prefect import flow, task

from .db import SessionLocal, init_db
from .ingestion.pipeline import ingest_csv
from .prioritization import daily_recommendations


@task(retries=2, retry_delay_seconds=30)
def ingest(path: str):
    with SessionLocal() as db:
        return ingest_csv(db, open(path, "rb").read(), source="csv")


@task
def recommend():
    with SessionLocal() as db:
        return daily_recommendations(db)


@flow(name="nexusiq-daily")
def daily(path: str = "data/sample_companies.csv"):
    init_db()
    ingest(path)
    return recommend()


if __name__ == "__main__":
    daily()
