from __future__ import annotations

from scout.agents.signals import find_signals
from scout.context import RunContext
from scout.llm import BudgetExceeded
from scout.schemas import Candidate, Evidence, ProductProfile, Segment


def _inputs():
    profile = ProductProfile(
        name="SiteSnap", one_liner="Progress reports", problem="Manual reports",
        buyer_type="b2b",
    )
    segment = Segment(
        id="s1", name="Contractors", why="Multiple sites",
        playbook="construction", buying_signals=["new construction site"],
    )
    candidate = Candidate(
        id="c1", name="Acme Bâtiment", website="", domain="", city="Lyon",
        registry_id="FR-SIREN:123456789", segment_id="s1",
        evidence=[Evidence(source_id="e1", url="https://acme.example", title="Acme", snippet="Company")],
    )
    return profile, segment, candidate


def test_offline_finds_only_company_timing_signals(monkeypatch, tmp_path):
    monkeypatch.setenv("SCOUT_PROVIDER_OVERRIDE", "mock")
    monkeypatch.setenv("SCOUT_OFFLINE", "1")
    monkeypatch.setattr(
        "scout.agents.signals.search",
        lambda query, *args, **kwargs: [
            {
                "url": "https://acme.example/news",
                "title": "Acme Bâtiment opens a new site in Lyon",
                "snippet": "Acme Bâtiment opened a new construction site in Lyon in June 2026.",
            },
            {
                "url": "https://other.example/news",
                "title": "Other Company hiring",
                "snippet": "Other Company is hiring site managers.",
            },
        ],
    )
    profile, segment, candidate = _inputs()
    ctx = RunContext(log=lambda _: None)

    evidence = find_signals(profile, segment, candidate, ctx)

    assert len(evidence) == 1
    assert evidence[0].url == "https://acme.example/news"
    assert "June 2026" in evidence[0].snippet
    assert evidence[0].source_id not in {e.source_id for e in candidate.evidence}


def test_signals_filter_personal_urls_and_remove_contact_details(monkeypatch):
    monkeypatch.setattr(
        "scout.agents.signals.search",
        lambda query, *args, **kwargs: [
            {"url": "https://linkedin.com/in/acme", "title": "Acme hiring", "snippet": "Acme hiring"},
            {
                "url": "https://acme.example/news",
                "title": "Acme hiring",
                "snippet": "Acme recruits staff; contact jobs@example.org or +33 1 23 45 67 89.",
            },
        ],
    )
    profile, segment, candidate = _inputs()
    ctx = RunContext(log=lambda _: None)
    monkeypatch.setattr(ctx.router, "call_json", lambda *args, **kwargs: type("Selection", (), {"keep": [0, 1]})())

    evidence = find_signals(profile, segment, candidate, ctx)

    assert len(evidence) == 1
    assert "linkedin" not in evidence[0].url
    assert "jobs@example.org" not in evidence[0].snippet
    assert "+33 1 23 45 67 89" not in evidence[0].snippet


def test_budget_exhaustion_returns_no_signals(monkeypatch):
    monkeypatch.setattr(
        "scout.agents.signals.search",
        lambda query, *args, **kwargs: [{"url": "https://acme.example", "title": "Acme hiring", "snippet": "Hiring"}],
    )
    profile, segment, candidate = _inputs()
    ctx = RunContext(log=lambda _: None)
    monkeypatch.setattr(ctx.router, "call_json", lambda *args, **kwargs: (_ for _ in ()).throw(BudgetExceeded()))

    assert find_signals(profile, segment, candidate, ctx) == []
