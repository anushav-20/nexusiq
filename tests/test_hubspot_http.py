import base64
import hashlib
import hmac
import json
import time

import httpx

from app.config import settings
from app.ingestion.pipeline import ingest_records
from app.models import Company, SyncLog
from app.sync.hubspot import HubSpotClient, pull_companies, push_company, verify_signature


def client_for(handler):
    return HubSpotClient("tok", httpx.Client(base_url="https://api.hubapi.com", transport=httpx.MockTransport(handler)))


def test_pull_paginates_merges_and_sets_hubspot_id(db):
    seen = []

    def handler(req):
        seen.append((req.url.params.get("after"), req.headers["authorization"]))
        if req.url.params.get("after") is None:
            return httpx.Response(200, json={"results": [{"id": "11", "properties": {"name": "Acme Inc", "domain": "acme.com", "numberofemployees": "120"}}],
                                             "paging": {"next": {"after": "p2"}}})
        return httpx.Response(200, json={"results": [{"id": "12", "properties": {"name": "Globex", "domain": "globex.io"}}]})

    out = pull_companies(db, client_for(handler), sleep=lambda s: None)
    assert out["pages"] == 2 and out["created"] == 2
    assert seen == [(None, "Bearer tok"), ("p2", "Bearer tok")]
    assert db.query(Company).filter_by(domain="acme.com").one().hubspot_id == "11"


def test_push_retries_on_429_then_succeeds_and_gives_up_on_4xx(db):
    ingest_records(db, [{"name": "Acme", "domain": "acme.com"}], "t")
    c, calls = db.query(Company).one(), []

    def flaky(req):
        calls.append(req.method)
        return httpx.Response(429) if len(calls) < 3 else httpx.Response(201, json={"id": "99"})

    log = push_company(db, c, client_for(flaky), sleep=lambda s: None)
    assert log.status == "ok" and log.detail["attempts"] == 3 and c.hubspot_id == "99"
    assert calls == ["POST", "POST", "POST"]
    bad = push_company(db, c, client_for(lambda r: httpx.Response(400, json={})), sleep=lambda s: None)
    assert bad.status == "error" and db.query(SyncLog).count() == 2


def _sign(secret, method, uri, body, ts):
    return base64.b64encode(hmac.new(secret.encode(), (method + uri).encode() + body + ts.encode(), hashlib.sha256).digest()).decode()


def test_signature_verification_unit():
    ts, body = str(int(time.time() * 1000)), b"[]"
    sig = _sign("s", "POST", "https://x.test/webhooks/hubspot", body, ts)
    assert verify_signature("s", "POST", "https://x.test/webhooks/hubspot", body, ts, sig)
    assert not verify_signature("s", "POST", "https://x.test/webhooks/hubspot", b"[1]", ts, sig)
    assert not verify_signature("other", "POST", "https://x.test/webhooks/hubspot", body, ts, sig)
    old = str(int((time.time() - 3600) * 1000))
    assert not verify_signature("s", "POST", "https://x.test/webhooks/hubspot", body, old, _sign("s", "POST", "https://x.test/webhooks/hubspot", body, old))


def test_webhook_endpoint_requires_valid_signature(client, monkeypatch):
    monkeypatch.setattr(settings, "hubspot_webhook_secret", "s")
    monkeypatch.setattr(settings, "public_base_url", "https://api.example.com")
    monkeypatch.setattr(settings, "api_key", "k")  # webhooks must not need our API key once signed
    body = json.dumps([{"objectId": "1", "propertyName": "industry", "propertyValue": "SaaS"}]).encode()
    ts = str(int(time.time() * 1000))
    good = {"X-HubSpot-Request-Timestamp": ts, "X-HubSpot-Signature-v3": _sign("s", "POST", "https://api.example.com/webhooks/hubspot", body, ts)}
    assert client.post("/webhooks/hubspot", content=body).status_code == 401
    assert client.post("/webhooks/hubspot", content=body, headers={**good, "X-HubSpot-Signature-v3": "bad"}).status_code == 401
    assert client.post("/webhooks/hubspot", content=body, headers=good).status_code == 200
