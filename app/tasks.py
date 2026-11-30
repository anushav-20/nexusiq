"""Celery background jobs (broker: Redis)."""
from celery import Celery

from .config import settings
from .db import SessionLocal
from .prioritization import daily_recommendations
from .search import refresh_embeddings

celery = Celery("nexusiq", broker=settings.redis_url, backend=settings.redis_url)
celery.conf.beat_schedule = {"daily-recs": {"task": "nexusiq.daily_recommendations", "schedule": 86400}}


@celery.task(name="nexusiq.daily_recommendations")
def run_daily_recommendations():
    db = SessionLocal()
    try:
        refresh_embeddings(db)
        return daily_recommendations(db)
    finally:
        db.close()
