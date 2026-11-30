from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, UploadFile
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.responses import Response

from . import sales_intel
from .ai.research import research_company
from .security import require_api_key
from .db import get_db, init_db
from .ingestion.pipeline import ingest_csv, ingest_records
from .models import Company, LeadScore, SyncLog
from .prioritization import daily_recommendations
from .processing.dedupe import find_duplicates
from .scoring.engine import explain, score_company
from .sync.hubspot import HubSpotClient, handle_webhook, push_company

INGESTED = Counter("nexusiq_records_ingested_total", "Company records ingested", ["source"])
SCORED = Counter("nexusiq_scores_computed_total", "Lead scores computed")


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title="NexusIQ", description="Autonomous GTM Intelligence Platform", lifespan=lifespan,
              dependencies=[Depends(require_api_key)])


def _company(db: Session, cid: int) -> Company:
    c = db.get(Company, cid)
    if not c:
        raise HTTPException(404, "company not found")
    return c


def _out(c: Company) -> dict:
    return {"id": c.id, "name": c.name, "domain": c.domain, "industry": c.industry, "country": c.country,
            "employee_count": c.employee_count, "funding_total": c.funding_total, "open_roles": c.open_roles,
            "sources": c.sources, "summary": c.summary, "hubspot_id": c.hubspot_id,
            "contacts": [{"name": x.name, "email": x.email, "title": x.title,
                          "is_decision_maker": x.is_decision_maker} for x in c.contacts]}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/ingest/records")
def ingest_json(records: list[dict], source: str = "api", db: Session = Depends(get_db)):
    r = ingest_records(db, records, source)
    INGESTED.labels(source).inc(r["created"] + r["updated"])
    return r


@app.post("/ingest/csv")
async def ingest_csv_upload(file: UploadFile, db: Session = Depends(get_db)):
    r = ingest_csv(db, await file.read())
    INGESTED.labels("csv").inc(r["created"] + r["updated"])
    return r


@app.get("/companies")
def list_companies(db: Session = Depends(get_db)):
    return [_out(c) for c in db.scalars(select(Company).order_by(Company.id))]


@app.get("/companies/duplicates")
def duplicates(db: Session = Depends(get_db)):
    return [{"a": a, "b": b, "similarity": s} for a, b, s in find_duplicates(db)]


@app.get("/companies/{cid}")
def get_company(cid: int, db: Session = Depends(get_db)):
    return _out(_company(db, cid))


@app.post("/companies/{cid}/research")
def research(cid: int, db: Session = Depends(get_db)):
    return research_company(db, _company(db, cid))


@app.post("/companies/{cid}/score")
def score(cid: int, db: Session = Depends(get_db)):
    row = score_company(db, _company(db, cid))
    SCORED.inc()
    return {"score": row.score, "breakdown": row.breakdown, "explanation": explain(row.breakdown)}


@app.get("/companies/{cid}/score/history")
def score_history(cid: int, db: Session = Depends(get_db)):
    rows = db.scalars(select(LeadScore).where(LeadScore.company_id == cid).order_by(LeadScore.id))
    return [{"score": r.score, "at": r.created_at.isoformat()} for r in rows]


@app.get("/recommendations/daily")
def recommendations(limit: int = 10, db: Session = Depends(get_db)):
    return daily_recommendations(db, limit)


@app.get("/companies/{cid}/outreach")
def outreach(cid: int, db: Session = Depends(get_db)):
    return sales_intel.outreach(_company(db, cid))


@app.get("/companies/{cid}/proposal")
def proposal(cid: int, db: Session = Depends(get_db)):
    return sales_intel.proposal(_company(db, cid))


def get_hubspot() -> HubSpotClient:
    return HubSpotClient()


@app.post("/companies/{cid}/sync")
def sync(cid: int, db: Session = Depends(get_db), hs: HubSpotClient = Depends(get_hubspot)):
    log = push_company(db, _company(db, cid), hs)
    return {"status": log.status, "detail": log.detail}


@app.post("/webhooks/hubspot")
def hubspot_webhook(events: list[dict], db: Session = Depends(get_db)):
    return [{"status": handle_webhook(db, e).status} for e in events]


@app.get("/sync/history")
def sync_history(db: Session = Depends(get_db)):
    return [{"id": r.id, "company_id": r.company_id, "direction": r.direction, "status": r.status,
             "detail": r.detail} for r in db.scalars(select(SyncLog).order_by(SyncLog.id.desc()).limit(100))]
