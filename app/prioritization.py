from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Company, LeadScore
from .scoring.engine import explain, score_company


def daily_recommendations(db: Session, limit: int = 10, rescore: bool = True) -> list[dict]:
    out = []
    for c in db.scalars(select(Company)):
        prev = db.scalar(select(LeadScore).where(LeadScore.company_id == c.id).order_by(LeadScore.id.desc()))
        cur = score_company(db, c) if rescore else prev
        if cur is None:
            continue
        delta = round(cur.score - prev.score, 1) if prev and rescore else 0.0
        top = max(cur.breakdown.items(), key=lambda kv: kv[1]["points"])
        dm = next((x for x in c.contacts if x.is_decision_maker), None) or (c.contacts[0] if c.contacts else None)
        reason = f"Top driver — {top[0]}: {top[1]['reason']}."
        if delta:
            reason += f" Score moved {delta:+} since last run."
        out.append({
            "company_id": c.id, "company": c.name, "score": cur.score, "delta": delta, "reason": reason,
            "explanation": explain(cur.breakdown),
            "contact": {"name": dm.name, "title": dm.title, "email": dm.email} if dm else None,
        })
    out.sort(key=lambda r: (r["score"], r["delta"]), reverse=True)
    return out[:limit]
