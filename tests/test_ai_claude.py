from types import SimpleNamespace

import pytest

from app.ai import claude
from app.ai.research import research_company
from app.config import settings
from app.ingestion.pipeline import ingest_records
from app.models import Company


class FakeAnthropic:
    """Stands in for anthropic.Anthropic; records the request so the wiring can be asserted."""
    def __init__(self, text):
        self.text, self.calls = text, []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)])


@pytest.fixture()
def company(db):
    ingest_records(db, [{"name": "Acme", "industry": "SaaS", "employees": 200, "contact_name": "Dana", "contact_title": "CTO"}], "t")
    return db.query(Company).one()


def _use(monkeypatch, text):
    fake = FakeAnthropic(text)
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    monkeypatch.setattr(claude, "_client", lambda: fake)
    return fake


def test_valid_claude_output_is_accepted(db, company, monkeypatch):
    fake = _use(monkeypatch, 'Sure! {"summary": "Acme sells analytics.", "opportunities": ["upsell"], "decision_makers": ["Dana"]}')
    r = research_company(db, company)
    assert r["source"] == "claude" and r["decision_makers"] == ["Dana"] and company.summary == "Acme sells analytics."
    assert fake.calls[0]["model"] == settings.claude_model and "Acme" in fake.calls[0]["messages"][0]["content"]


@pytest.mark.parametrize("bad", ['{"summary": ""}', '{"summary": "ok", "opportunities": "not-a-list"}',
                                 '{"summary": "ok", "decision_makers": [{"name": "Dana"}]}', "I could not do that"])
def test_invalid_claude_output_falls_back_and_is_not_stored(db, company, monkeypatch, bad):
    _use(monkeypatch, bad)
    r = research_company(db, company)
    assert r["source"] == "heuristic" and company.summary.startswith("Acme")
    if bad.startswith("{"):
        assert "validation error" in r["ai_error"]
