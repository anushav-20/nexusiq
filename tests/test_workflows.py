import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import Company

prefect = pytest.importorskip("prefect")


@pytest.fixture()
def factory(monkeypatch):
    import app.models  # noqa: F401
    import app.flows as flows
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    f = sessionmaker(bind=eng, expire_on_commit=False)
    for mod in ("app.flows", "app.tasks"):
        monkeypatch.setattr(f"{mod}.SessionLocal", f)
    monkeypatch.setattr(flows, "init_db", lambda: None)
    return f


@pytest.fixture(scope="module")
def harness():
    from prefect.testing.utilities import prefect_test_harness
    with prefect_test_harness():
        yield


def test_flow_runs_end_to_end(factory, harness):
    from app.flows import daily
    recs = daily("data/sample_companies.csv")
    assert recs and recs[0]["score"] >= recs[-1]["score"]
    with factory() as db:
        assert db.query(Company).count() == 3 and all(c.embedding for c in db.query(Company))


def test_ingest_task_retries_then_recovers(factory, harness, monkeypatch):
    import app.flows as flows
    calls = {"n": 0}
    real = flows._ingest_file

    def flaky(path):
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("source unavailable")
        return real(path)

    monkeypatch.setattr(flows, "_ingest_file", flaky)
    monkeypatch.setattr(flows, "ingest", flows.ingest.with_options(retry_delay_seconds=0))
    recs = flows.daily("data/sample_companies.csv")
    assert calls["n"] == 3 and recs


def test_flow_is_scheduled_daily_at_7(monkeypatch):
    from app.flows import schedule
    dep = schedule()
    assert dep.name == "nexusiq-daily"
    assert any(getattr(s.schedule, "cron", None) == "0 7 * * *" for s in dep.schedules)


def test_celery_task_runs_against_the_database(factory):
    from app.ingestion.pipeline import ingest_records
    from app.tasks import run_daily_recommendations
    with factory() as db:
        ingest_records(db, [{"name": "Acme", "domain": "acme.com", "industry": "SaaS", "employees": 100}], "t")
    out = run_daily_recommendations.run()
    assert out[0]["company"] == "Acme"
