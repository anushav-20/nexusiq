"""Data-quality metrics over the unified company/contact tables."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Company, Contact
from .processing.dedupe import find_duplicates

COMPANY_FIELDS = ["domain", "industry", "country", "employee_count", "funding_total", "open_roles", "summary"]


def completeness(c: Company) -> float:
    return sum(getattr(c, f) not in (None, "") for f in COMPANY_FIELDS) / len(COMPANY_FIELDS)


def report(db: Session) -> dict:
    companies = list(db.scalars(select(Company)))
    contacts = list(db.scalars(select(Contact)))
    n = len(companies)
    fill = {f: round(sum(getattr(c, f) not in (None, "") for c in companies) / n, 3) if n else None for f in COMPANY_FIELDS}
    with_contact = {c.company_id for c in contacts}
    return {
        "companies": n, "contacts": len(contacts),
        "avg_completeness": round(sum(completeness(c) for c in companies) / n, 3) if n else None,
        "field_fill_rate": fill,
        "companies_without_contacts": sum(c.id not in with_contact for c in companies),
        "decision_maker_coverage": round(len({c.company_id for c in contacts if c.is_decision_maker}) / n, 3) if n else None,
        "contacts_with_email": sum(bool(c.email) for c in contacts),
        "duplicate_candidates": len(find_duplicates(db)),
        "least_complete": [{"id": c.id, "name": c.name, "completeness": round(completeness(c), 2)}
                           for c in sorted(companies, key=completeness)[:5]],
    }
