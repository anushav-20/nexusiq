import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ.pop("ANTHROPIC_API_KEY", None)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app, get_hubspot


class FakeHubSpot:
    def __init__(self):
        self.calls = []

    def upsert_company(self, props, hubspot_id):
        self.calls.append((props, hubspot_id))
        return hubspot_id or "hs-1"


@pytest.fixture()
def db():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    import app.models  # noqa: F401
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng, expire_on_commit=False)()
    yield s
    s.close()


@pytest.fixture()
def client(db):
    fake = FakeHubSpot()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_hubspot] = lambda: fake
    c = TestClient(app)
    c.fake_hubspot = fake
    yield c
    app.dependency_overrides.clear()
