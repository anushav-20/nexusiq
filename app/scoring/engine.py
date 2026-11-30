"""Configurable, explainable lead scoring. Each rule yields (points, reason)."""
from datetime import date

from sqlalchemy.orm import Session

from ..models import Company, LeadScore

DEFAULT_CONFIG = {
    "target_industries": ["software", "saas", "fintech", "healthtech", "ecommerce"],
    "weights": {"size": 25, "industry": 20, "funding": 25, "hiring": 15, "engagement": 15},
    "ideal_employees": [50, 1000],
    "funding_recency_days": 365,
}


def _size(c, cfg, w):
    lo, hi = cfg["ideal_employees"]
    n = c.employee_count
    if n is None:
        return 0, "Employee count unknown"
    if lo <= n <= hi:
        return w, f"{n} employees is inside the ideal range {lo}-{hi}"
    return w * 0.4, f"{n} employees is outside the ideal range {lo}-{hi}"


def _industry(c, cfg, w):
    if not c.industry:
        return 0, "Industry unknown"
    if c.industry.lower() in cfg["target_industries"]:
        return w, f"{c.industry} is a target industry"
    return w * 0.25, f"{c.industry} is not a target industry"


def _funding(c, cfg, w, today=None):
    today = today or date.today()
    if not c.funding_total:
        return 0, "No funding information"
    base = min(c.funding_total / 20_000_000, 1.0) * w * 0.6
    note = f"${c.funding_total:,.0f} raised"
    if c.last_funding_date:
        age = (today - c.last_funding_date).days
        if 0 <= age <= cfg["funding_recency_days"]:
            base += w * 0.4 * (1 - age / cfg["funding_recency_days"])
            note += f", last round {age} days ago"
    return min(base, w), note


def _hiring(c, cfg, w):
    n = c.open_roles or 0
    return min(n / 10, 1.0) * w, f"{n} open roles"


def _engagement(c, cfg, w):
    e = c.engagement_score or 0
    return min(e / 100, 1.0) * w, f"Engagement score {e:.0f}/100"


RULES = {"size": _size, "industry": _industry, "funding": _funding, "hiring": _hiring, "engagement": _engagement}


def compute_score(c: Company, config: dict | None = None) -> dict:
    cfg = {**DEFAULT_CONFIG, **(config or {})}
    breakdown, total = {}, 0.0
    for name, fn in RULES.items():
        w = cfg["weights"].get(name, 0)
        pts, why = fn(c, cfg, w)
        breakdown[name] = {"points": round(pts, 1), "max": w, "reason": why}
        total += pts
    max_total = sum(cfg["weights"].values()) or 1
    return {"score": round(total / max_total * 100, 1), "breakdown": breakdown}


def score_company(db: Session, c: Company, config: dict | None = None) -> LeadScore:
    r = compute_score(c, config)
    row = LeadScore(company_id=c.id, score=r["score"], breakdown=r["breakdown"])
    db.add(row)
    db.commit()
    return row


def explain(breakdown: dict) -> str:
    ranked = sorted(breakdown.items(), key=lambda kv: kv[1]["points"], reverse=True)
    return "; ".join(f"{k}: {v['points']}/{v['max']} ({v['reason']})" for k, v in ranked)
