import httpx
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Company, SyncLog, utcnow

BASE = "https://api.hubapi.com"
# local attribute -> HubSpot property
FIELD_MAP = {"name": "name", "domain": "domain", "industry": "industry",
             "employee_count": "numberofemployees", "country": "country"}


class HubSpotClient:
    def __init__(self, token: str | None = None, client: httpx.Client | None = None):
        self.http = client or httpx.Client(base_url=BASE, timeout=15)
        self.token = token or settings.hubspot_token

    def _h(self):
        return {"Authorization": f"Bearer {self.token}"}

    def upsert_company(self, props: dict, hubspot_id: str | None) -> str:
        if hubspot_id:
            r = self.http.patch(f"/crm/v3/objects/companies/{hubspot_id}", json={"properties": props}, headers=self._h())
        else:
            r = self.http.post("/crm/v3/objects/companies", json={"properties": props}, headers=self._h())
        r.raise_for_status()
        return str(r.json()["id"])


def push_company(db: Session, c: Company, client: HubSpotClient) -> SyncLog:
    props = {hs: getattr(c, local) for local, hs in FIELD_MAP.items() if getattr(c, local) is not None}
    try:
        c.hubspot_id = client.upsert_company(props, c.hubspot_id)
        c.last_synced_at = utcnow()
        log = SyncLog(company_id=c.id, direction="push", status="ok", detail={"properties": props})
    except Exception as e:  # network / API failure is recorded, not raised
        log = SyncLog(company_id=c.id, direction="push", status="error", detail={"error": str(e)})
    db.add(log)
    db.commit()
    return log


def handle_webhook(db: Session, event: dict) -> SyncLog:
    """Apply an incoming HubSpot property change. If our record changed locally after the
    last sync *and* the value differs, record a conflict instead of overwriting."""
    from sqlalchemy import select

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
    from datetime import timezone
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
