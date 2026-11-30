import io

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Company, Contact
from ..processing.dedupe import find_match
from ..processing.normalize import normalize_domain, normalize_email, normalize_name, to_float, to_int

_FIELDS = ["industry", "country", "employee_count", "funding_total", "last_funding_date", "open_roles", "engagement_score"]


def _clean(rec: dict) -> dict:
    d = {
        "name": (rec.get("name") or rec.get("company") or "").strip(),
        "domain": normalize_domain(rec.get("domain") or rec.get("website")),
        "industry": (rec.get("industry") or None),
        "country": (rec.get("country") or None),
        "employee_count": to_int(rec.get("employee_count") or rec.get("employees")),
        "funding_total": to_float(rec.get("funding_total") or rec.get("funding")),
        "open_roles": to_int(rec.get("open_roles") or rec.get("hiring")),
        "engagement_score": to_float(rec.get("engagement_score")),
    }
    lf = rec.get("last_funding_date")
    if lf:
        parsed = pd.to_datetime(lf, errors="coerce")
        d["last_funding_date"] = None if pd.isna(parsed) else parsed.date()
    else:
        d["last_funding_date"] = None
    d["contacts"] = rec.get("contacts") or []
    if rec.get("contact_email") or rec.get("contact_name"):
        d["contacts"].append(
            {"name": rec.get("contact_name"), "email": rec.get("contact_email"), "title": rec.get("contact_title")}
        )
    return d


def upsert_company(db: Session, rec: dict, source: str) -> tuple[Company, bool]:
    d = _clean(rec)
    if not d["name"]:
        raise ValueError("record has no company name")
    company = find_match(db, d["name"], d["domain"])
    created = company is None
    if created:
        company = Company(name=d["name"], normalized_name=normalize_name(d["name"]), sources=[])
        db.add(company)
    # Fill gaps only: never overwrite a populated field with a blank, enrich missing ones.
    if d["domain"] and not company.domain:
        company.domain = d["domain"]
    for f in _FIELDS:
        if d.get(f) is not None and (getattr(company, f) is None or created):
            setattr(company, f, d[f])
    if rec.get("hubspot_id") and not company.hubspot_id:
        company.hubspot_id = str(rec["hubspot_id"])
    company.sources = sorted(set(company.sources or []) | {source})
    db.flush()
    existing = {c.email for c in company.contacts if c.email}
    for c in d["contacts"]:
        email = normalize_email(c.get("email"))
        if not c.get("name") or (email and email in existing):
            continue
        db.add(Contact(company_id=company.id, name=c["name"], email=email, title=c.get("title"),
                       is_decision_maker=is_decision_maker(c.get("title"))))
        if email:
            existing.add(email)
    return company, created


DECISION_TITLES = ("chief", "cto", "ceo", "cfo", "vp", "vice president", "head of", "director", "founder", "owner")


def is_decision_maker(title: str | None) -> bool:
    t = (title or "").lower()
    return any(k in t for k in DECISION_TITLES)


def ingest_records(db: Session, records: list[dict], source: str) -> dict:
    created = updated = failed = invalid_emails = 0
    errors = []
    for r in records:
        raw = [r.get("contact_email")] + [c.get("email") for c in (r.get("contacts") or [])]
        invalid_emails += sum(1 for e in raw if e and not normalize_email(e))
        try:
            _, was_new = upsert_company(db, r, source)
            created += was_new
            updated += not was_new
        except ValueError as e:
            failed += 1
            errors.append(str(e))
    db.commit()
    return {"created": created, "updated": updated, "failed": failed, "invalid_emails": invalid_emails, "errors": errors[:10]}


def ingest_csv(db: Session, content: bytes, source: str = "csv") -> dict:
    df = pd.read_csv(io.BytesIO(content), dtype=str).fillna("")
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    return ingest_records(db, df.to_dict("records"), source)
