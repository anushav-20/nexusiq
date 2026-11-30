from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Company
from .normalize import normalize_name

FUZZY_THRESHOLD = 92


def find_match(db: Session, name: str, domain: str | None) -> Company | None:
    """Match by domain first (strongest), then exact/fuzzy normalized name."""
    if domain:
        hit = db.scalar(select(Company).where(Company.domain == domain))
        if hit:
            return hit
    norm = normalize_name(name)
    if not norm:
        return None
    hit = db.scalar(select(Company).where(Company.normalized_name == norm))
    if hit and not (domain and hit.domain and hit.domain != domain):
        return hit
    best, best_score = None, 0.0
    for c in db.scalars(select(Company)):
        # Never fuzzy-merge two companies that both have, and disagree on, a domain.
        if domain and c.domain and c.domain != domain:
            continue
        s = fuzz.ratio(norm, c.normalized_name)
        if s > best_score:
            best, best_score = c, s
    return best if best_score >= FUZZY_THRESHOLD else None


def find_duplicates(db: Session) -> list[tuple[int, int, float]]:
    cs = list(db.scalars(select(Company)))
    out = []
    for i, a in enumerate(cs):
        for b in cs[i + 1:]:
            if a.domain and a.domain == b.domain:
                out.append((a.id, b.id, 100.0))
                continue
            if a.domain and b.domain and a.domain != b.domain:
                continue
            s = fuzz.ratio(a.normalized_name, b.normalized_name)
            if s >= FUZZY_THRESHOLD:
                out.append((a.id, b.id, float(s)))
    return out
