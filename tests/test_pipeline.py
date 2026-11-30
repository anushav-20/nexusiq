from app.ingestion.pipeline import ingest_csv, ingest_records
from app.models import Company
from app.processing.normalize import normalize_domain, normalize_name, to_float
from app.scoring.engine import compute_score


def test_normalizers():
    assert normalize_name("Acme, Inc.") == "acme"
    assert normalize_domain("https://www.Acme.com/about") == "acme.com"
    assert to_float("$20M") == 20_000_000


def test_dedupe_by_domain_and_fuzzy_name(db):
    r = ingest_records(db, [
        {"name": "Acme Inc", "domain": "acme.com", "employees": "120"},
        {"name": "ACME Incorporated", "website": "https://www.acme.com", "industry": "SaaS"},
        {"name": "Globex Corporation", "domain": "globex.com"},
        {"name": "Globex Corp", "domain": "globex.io"},  # different domain => separate company
    ], "test")
    assert r["created"] == 3 and r["updated"] == 1
    acme = db.query(Company).filter_by(domain="acme.com").one()
    assert acme.employee_count == 120 and acme.industry == "SaaS"  # enriched across sources


def test_csv_ingest_and_contacts(db):
    csv = b"Company,Website,Employees,Funding,Contact Name,Contact Email,Contact Title\n" \
          b"Initech,initech.com,300,$15M,Bill Lumbergh,BILL@initech.com,VP Engineering\n" \
          b",nope.com,1,,,,\n"
    r = ingest_csv(db, csv)
    assert r["created"] == 1 and r["failed"] == 1
    c = db.query(Company).one()
    assert c.funding_total == 15_000_000
    assert c.contacts[0].email == "bill@initech.com" and c.contacts[0].is_decision_maker


def test_score_is_explainable_and_bounded(db):
    ingest_records(db, [{"name": "Rich", "industry": "fintech", "employees": 200, "funding": "20M",
                         "open_roles": 15, "engagement_score": 100, "last_funding_date": "2099-01-01"}], "t")
    c = db.query(Company).one()
    r = compute_score(c)
    assert 0 <= r["score"] <= 100
    assert set(r["breakdown"]) == {"size", "industry", "funding", "hiring", "engagement"}
    assert all("reason" in v for v in r["breakdown"].values())
