def _seed(client):
    client.post("/ingest/records", json=[
        {"name": "Hot Co", "domain": "hot.com", "industry": "saas", "employees": 150, "funding": "18M",
         "open_roles": 12, "engagement_score": 80, "contact_name": "Ada Lovelace",
         "contact_email": "ada@hot.com", "contact_title": "CTO"},
        {"name": "Cold LLC", "domain": "cold.com", "employees": 3},
    ])


def test_daily_recommendations_rank_and_explain(client):
    _seed(client)
    recs = client.get("/recommendations/daily").json()
    assert recs[0]["company"] == "Hot Co" and recs[0]["score"] > recs[1]["score"]
    assert recs[0]["contact"]["name"] == "Ada Lovelace"
    # second run exposes score movement history
    client.post("/ingest/records", json=[{"name": "Cold LLC", "domain": "cold.com", "open_roles": 20}])
    assert len(client.get("/companies/1/score/history").json()) >= 1


def test_research_outreach_proposal_offline(client):
    _seed(client)
    assert client.post("/companies/1/research").json()["source"] == "heuristic"
    assert "Ada" in client.get("/companies/1/outreach").json()["email"]
    assert "markdown" in client.get("/companies/1/proposal").json()


def test_hubspot_push_and_conflict_detection(client):
    _seed(client)
    assert client.post("/companies/1/sync").json()["status"] == "ok"
    assert client.fake_hubspot.calls[0][1] is None
    # Webhook for a field changed in HubSpot while local edit is newer than last sync => conflict
    from app.models import Company
    db = client.app.dependency_overrides[__import__("app.db", fromlist=["get_db"]).get_db]()
    c = db.get(Company, 1)
    c.industry = "fintech-local"
    db.commit()
    res = client.post("/webhooks/hubspot", json=[{"objectId": "hs-1", "propertyName": "industry",
                                                  "propertyValue": "healthtech"}]).json()
    assert res[0]["status"] == "conflict"
    hist = client.get("/sync/history").json()
    assert {h["status"] for h in hist} >= {"ok", "conflict"}


def test_unknown_company_404_and_metrics(client):
    assert client.get("/companies/999").status_code == 404
    assert b"nexusiq_" in client.get("/metrics").content or client.get("/metrics").status_code == 200
