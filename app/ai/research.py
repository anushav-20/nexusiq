from sqlalchemy.orm import Session

from pydantic import ValidationError

from ..models import Company
from .claude import ask_json
from .schemas import CompanyResearch


def _facts(c: Company) -> dict:
    return {
        "name": c.name, "domain": c.domain, "industry": c.industry, "country": c.country,
        "employees": c.employee_count, "funding_total": c.funding_total,
        "last_funding_date": str(c.last_funding_date) if c.last_funding_date else None,
        "open_roles": c.open_roles,
        "contacts": [{"name": x.name, "title": x.title} for x in c.contacts],
    }


def _heuristic(c: Company) -> dict:
    opps = []
    if c.open_roles and c.open_roles >= 5:
        opps.append(f"Scaling fast ({c.open_roles} open roles): tooling to onboard and equip new hires.")
    if c.funding_total and c.funding_total >= 5_000_000:
        opps.append("Recently capitalised: budget likely available for growth tooling.")
    if c.employee_count and c.employee_count >= 200:
        opps.append("Mid-market scale: process automation and consolidation opportunities.")
    summary = (
        f"{c.name} is a {c.industry or 'company'}"
        f"{' based in ' + c.country if c.country else ''}"
        f"{' with ~' + str(c.employee_count) + ' employees' if c.employee_count else ''}."
    )
    dms = [x.name for x in c.contacts if x.is_decision_maker]
    return {"summary": summary, "opportunities": opps or ["Insufficient signals; enrich profile first."],
            "decision_makers": dms, "source": "heuristic"}


def research_company(db: Session, c: Company) -> dict:
    result = ask_json(
        "You are a B2B sales researcher. Given facts about a company return keys: "
        "summary (string), opportunities (list of strings), decision_makers (list of names).",
        str(_facts(c)),
    )
    ai_error = None
    if result is not None:
        try:
            result = {**CompanyResearch.model_validate(result).model_dump(), "source": "claude"}
        except ValidationError as e:  # never trust unvalidated model output
            ai_error, result = f"{e.error_count()} validation error(s)", None
    if result is None:
        result = _heuristic(c)
        if ai_error:
            result["ai_error"] = ai_error
    c.summary = result["summary"]
    db.commit()
    return result
