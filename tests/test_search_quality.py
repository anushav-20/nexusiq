from app.embeddings import cosine, embed_text
from app.ingestion.pipeline import ingest_records
from app.quality import report
from app.search import lookalikes, refresh_embeddings, search_text
from app.models import Company

RECS = [
    {"name": "PayFlow", "domain": "payflow.io", "industry": "Fintech", "employees": 120, "funding": "$20M", "country": "UK"},
    {"name": "LedgerLoop", "domain": "ledgerloop.com", "industry": "Fintech", "employees": 140, "funding": "$18M", "country": "UK"},
    {"name": "CartNest", "domain": "cartnest.com", "industry": "Ecommerce", "employees": 900, "funding": "$80M", "country": "US"},
]


def test_embedding_is_deterministic_normalised_and_meaningful():
    a, b = embed_text("fintech payments uk"), embed_text("fintech payments uk")
    assert a == b and abs(sum(x * x for x in a) - 1) < 1e-9
    assert cosine(a, embed_text("fintech payments london")) > cosine(a, embed_text("retail shoes marketplace"))


def test_lookalikes_rank_same_segment_first(db):
    ingest_records(db, RECS, "t")
    assert refresh_embeddings(db) == 3 and refresh_embeddings(db) == 0  # idempotent
    pay = db.query(Company).filter_by(name="PayFlow").one()
    hits = lookalikes(db, pay, limit=2)
    assert hits[0]["name"] == "LedgerLoop" and hits[0]["similarity"] > hits[1]["similarity"]
    assert all(h["company_id"] != pay.id for h in hits)
    assert search_text(db, "fintech uk", 1)[0]["industry"] == "Fintech"


def test_search_endpoints(client):
    client.post("/ingest/records", json=RECS)
    assert client.get("/search", params={"q": "ecommerce retail us", "limit": 1}).json()[0]["name"] == "CartNest"
    assert client.get("/companies/1/lookalikes").json()[0]["name"] == "LedgerLoop"
    assert client.post("/embeddings/refresh").json()["embedded"] == 3


def test_quality_report_and_invalid_email_count(db, client):
    r = client.post("/ingest/records", json=[{"name": "Solo", "contact_name": "A B", "contact_email": "not-an-email"},
                                             {"name": "Full Co", "domain": "full.com", "industry": "SaaS", "country": "US",
                                              "employees": 50, "funding": "5M", "open_roles": 3,
                                              "contact_name": "C D", "contact_email": "c@full.com", "contact_title": "CTO"}]).json()
    assert r["invalid_emails"] == 1
    q = client.get("/quality/report").json()
    assert q["companies"] == 2 and q["contacts_with_email"] == 1 and q["decision_maker_coverage"] == 0.5
    assert q["least_complete"][0]["name"] == "Solo" and 0 < q["avg_completeness"] < 1
    assert q["field_fill_rate"]["domain"] == 0.5
