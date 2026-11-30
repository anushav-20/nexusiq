"""Runs only when TEST_POSTGRES_URL points at a PostgreSQL server with the pgvector extension available
(CI starts the pgvector/pgvector image). Verifies the real `vector` column and the `<=>` operator."""
import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_POSTGRES_URL not set")


@pytest.fixture()
def pg():
    from app.db import Base, init_db
    eng = create_engine(URL)
    Base.metadata.drop_all(eng)
    init_db(eng)
    s = sessionmaker(bind=eng, expire_on_commit=False)()
    yield s
    s.close()
    Base.metadata.drop_all(eng)


def test_embedding_column_is_a_pgvector_type(pg):
    row = pg.execute(text("SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                          "WHERE attrelid = 'companies'::regclass AND attname = 'embedding'")).scalar()
    assert row == "vector(64)"


def test_lookalikes_use_the_database_cosine_operator(pg):
    from app.ingestion.pipeline import ingest_records
    from app.models import Company
    from app.search import lookalikes, refresh_embeddings, search_text
    ingest_records(pg, [
        {"name": "PayFlow", "domain": "payflow.io", "industry": "Fintech", "employees": 120, "funding": "$20M", "country": "UK"},
        {"name": "LedgerLoop", "domain": "ledgerloop.com", "industry": "Fintech", "employees": 140, "funding": "$18M", "country": "UK"},
        {"name": "CartNest", "domain": "cartnest.com", "industry": "Ecommerce", "employees": 900, "funding": "$80M", "country": "US"},
    ], "t")
    assert refresh_embeddings(pg) == 3
    assert pg.get_bind().dialect.name == "postgresql"
    hits = lookalikes(pg, pg.query(Company).filter_by(name="PayFlow").one(), limit=2)
    assert hits[0]["name"] == "LedgerLoop" and hits[0]["similarity"] > hits[1]["similarity"]
    assert search_text(pg, "ecommerce retail us", 1)[0]["name"] == "CartNest"
