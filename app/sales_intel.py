from .ai.claude import ask_claude
from .models import Company


def outreach(c: Company) -> dict:
    dm = next((x for x in c.contacts if x.is_decision_maker), None) or (c.contacts[0] if c.contacts else None)
    hooks = []
    if c.open_roles and c.open_roles >= 3:
        hooks.append(f"you're hiring for {c.open_roles} roles")
    if c.funding_total:
        hooks.append(f"your recent ${c.funding_total / 1e6:.0f}M funding")
    greeting = f"Hi {dm.name.split()[0]}," if dm else "Hi there,"
    hook = " and ".join(hooks) or f"what {c.name} is building"
    fallback = (f"{greeting}\n\nCongrats on {hook}. Teams at this stage usually hit scaling friction in "
                f"go-to-market operations. Worth a 15 minute chat?\n")
    text = ask_claude("You write concise, specific B2B outreach emails under 90 words.",
                      f"Company: {c.name}, industry {c.industry}, summary: {c.summary}. Hook: {hook}. "
                      f"Recipient: {dm.name + ', ' + (dm.title or '') if dm else 'unknown'}.")
    return {"email": text or fallback,
            "talking_points": [f"Reference {h}" for h in hooks] + [f"Ask how {c.name} measures pipeline today"]}


def proposal(c: Company) -> dict:
    sections = ["Executive summary", "Understanding of your situation", "Proposed solution", "Timeline", "Investment"]
    text = ask_claude("You write short structured B2B proposals in markdown.",
                      f"Draft a proposal outline for {c.name} ({c.industry}). Notes: {c.summary}")
    body = text or "\n".join(f"## {s}\n_TBD for {c.name}_" for s in sections)
    return {"sections": sections, "markdown": body}
