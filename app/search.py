"""Semantic search. On PostgreSQL the nearest-neighbour query runs inside the database with the pgvector
cosine-distance operator (`<=>`); on other databases (SQLite in tests) the same ranking is computed in Python."""
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .embeddings import company_text, cosine, embed_text
from .models import Company


def refresh_embeddings(db: Session, only_missing: bool = True) -> int:
    n = 0
    for c in db.scalars(select(Company)):
        if only_missing and c.embedding is not None:
            continue
        c.embedding = embed_text(company_text(c))
        n += 1
    db.commit()
    return n


def nearest(db: Session, vec: list[float], limit: int = 5, exclude_id: int | None = None) -> list[tuple[int, float]]:
    if db.get_bind().dialect.name == "postgresql":
        where = "embedding IS NOT NULL" + (" AND id <> :ex" if exclude_id is not None else "")
        rows = db.execute(
            text(f"SELECT id, 1 - (embedding <=> CAST(:q AS vector)) AS sim FROM companies WHERE {where} "
                 "ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k"),
            {"q": str([float(x) for x in vec]), "k": limit, **({"ex": exclude_id} if exclude_id is not None else {})})
        return [(r.id, float(r.sim)) for r in rows]
    scored = [(c.id, cosine(vec, c.embedding)) for c in db.scalars(select(Company))
              if c.embedding is not None and c.id != exclude_id]
    return sorted(scored, key=lambda t: t[1], reverse=True)[:limit]


def _hydrate(db: Session, hits):
    return [{"company_id": cid, "name": db.get(Company, cid).name, "industry": db.get(Company, cid).industry,
             "similarity": round(sim, 4)} for cid, sim in hits]


def lookalikes(db: Session, company: Company, limit: int = 5) -> list[dict]:
    if company.embedding is None:
        company.embedding = embed_text(company_text(company))
        db.commit()
    return _hydrate(db, nearest(db, company.embedding, limit, exclude_id=company.id))


def search_text(db: Session, query: str, limit: int = 5) -> list[dict]:
    return _hydrate(db, nearest(db, embed_text(query), limit))
