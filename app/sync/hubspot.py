import base64
import hashlib
import hmac
import time
from datetime import timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Company, SyncLog, utcnow
from ..resilience import retry_call

BASE = "https://api.hubapi.com"
# local attribute -> HubSpot property
FIELD_MAP = {"name": "name", "domain": "domain", "industry": "industry",
             "employee_count": "numberofemployees", "country": "country"}


class TransientHubSpotError(Exception):
    """429 / 5xx: worth retrying."""


class HubSpotClient:
    def __init__(self, token: str | None = None, client: httpx.Client | None = None):
        self.http = client or httpx.Client(base_url=BASE, timeout=15)
        self.token = token or settings.hubspot_token

    def _h(self):
        return {"Authorization": f"Bearer {self.token}"}

    @staticmethod
    def _check(r: httpx.Response):
        if r.status_code == 429 or r.status_code >= 500:
            raise TransientHubSpotError(f"HTTP {r.status_code}")
        r.raise_for_status()

    def upsert_company(self, props: dict, hubspot_id: str | None) -> str:
        if hubspot_id:
            r = self.http.patch(f"/crm/v3/objects/companies/{hubspot_id}", json={"properties": props}, headers=self._h())
        else:
            r = self.http.post("/crm/v3/objects/companies", json={"properties": props}, headers=self._h())
        self._check(r)
        return str(r.json()["id"])

    def list_companies(self, after: str | None = None, limit: int = 100) -> tuple[list[dict], str | None]:
        params = {"limit": limit, "properties": ",".join(FIELD_MAP.values())}
        if after:
            params["after"] = after
        r = self.http.get("/crm/v3/objects/companies", params=params, headers=self._h())
        self._check(r)
        body = r.json()
        return body.get("results", []), body.get("paging", {}).get("next", {}).get("after")


def pull_companies(db: Session, client: HubSpotClient, sleep=time.sleep, max_pages: int = 100) -> dict:
    """Page through HubSpot companies and merge them into the unified database."""
    from ..ingestion.pipeline import ingest_records

    records, after, pages = [], None, 0
    for _ in range(max_pages):
        results, after = retry_call(client.list_companies, after, attempts=4, backoff=1,
                                    retry_on=(TransientHubSpotError, httpx.TransportError), sleep=sleep)[0]
        pages += 1
        for r in results:
            p = r.get("properties", {})
            records.append({"name": p.get("name"), "domain": p.get("domain"), "industry": p.get("industry"),
                            "employees": p.get("numberofemployees"), "country": p.get("country"), "hubspot_id": r["id"]})
        if not after:
            break
    out = ingest_records(db, records, "hubspot")
    db.add(SyncLog(company_id=None, direction="pull", status="ok", detail={"pages": pages, **out}))
    db.commit()
    return {"pages": pages, **out}


def push_company(db: Session, c: Company, client: HubSpotClient, sleep=time.sleep) -> SyncLog:
    props = {hs: getattr(c, local) for local, hs in FIELD_MAP.items() if getattr(c, local) is not None}
    try:
        (c.hubspot_id, attempts) = retry_call(client.upsert_company, props, c.hubspot_id, attempts=3, backoff=1,
                                              retry_on=(TransientHubSpotError, httpx.TransportError), sleep=sleep)
        c.last_synced_at = utcnow()
        log = SyncLog(company_id=c.id, direction="push", status="ok", detail={"properties": props, "attempts": attempts})
    except Exception as e:  # recorded, never raised into the request
        log = SyncLog(company_id=c.id, direction="push", status="error", detail={"error": str(e)})
    db.add(log)
    db.commit()
    return log


def verify_signature(secret: str, method: str, uri: str, body: bytes, timestamp: str, signature: str,
                     now: float | None = None, tolerance: int = 300) -> bool:
    """HubSpot v3 webhook signature: base64(HMAC-SHA256(secret, method + uri + body + timestamp)), max 5 minutes old."""
    try:
        age = abs((now or time.time()) * 1000 - float(timestamp)) / 1000
    except ValueError:
        return False
    if age > tolerance:
        return False
    msg = method.encode() + uri.encode() + body + timestamp.encode()
    expected = base64.b64encode(hmac.new(secret.encode(), msg, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(expected, signature or "")


def handle_webhook(db: Session, event: dict) -> SyncLog:
    """Apply an incoming HubSpot property change. If our record changed locally after the
    last sync *and* the value differs, record a conflict instead of overwriting."""
    c = db.scalar(select(Company).where(Company.hubspot_id == str(event.get("objectId"))))
    if not c:
        log = SyncLog(company_id=None, direction="pull", status="error", detail={"reason": "unknown object", "event": event})
        db.add(log)
        db.commit()
        return log
    rev = {hs: local for local, hs in FIELD_MAP.items()}
    local = rev.get(event.get("propertyName"))
    if not local:
        log = SyncLog(company_id=c.id, direction="pull", status="ok", detail={"ignored": event.get("propertyName")})
    else:
        incoming = event.get("propertyValue")
        current = getattr(c, local)
        changed_locally = c.last_synced_at is None or _aware(c.updated_at) > _aware(c.last_synced_at)
        if str(current) != str(incoming) and changed_locally and current is not None:
            log = SyncLog(company_id=c.id, direction="pull", status="conflict",
                          detail={"field": local, "local": current, "hubspot": incoming})
        else:
            setattr(c, local, int(incoming) if local == "employee_count" else incoming)
            c.last_synced_at = utcnow()
            log = SyncLog(company_id=c.id, direction="pull", status="ok", detail={"field": local, "value": incoming})
    db.add(log)
    db.commit()
    return log


def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
