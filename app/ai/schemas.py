from pydantic import BaseModel, Field


class CompanyResearch(BaseModel):
    """Contract for what Claude must return. Anything that does not validate is rejected, never stored."""
    summary: str = Field(min_length=1, max_length=1000)
    opportunities: list[str] = Field(default_factory=list, max_length=10)
    decision_makers: list[str] = Field(default_factory=list, max_length=20)
