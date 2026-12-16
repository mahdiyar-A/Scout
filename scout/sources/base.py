"""Shared contract for every discovery source (registries, web search, code hosts).

A source turns a DiscoveryQuery into CompanyHit records. Sources never call an LLM, never return
personal data (no people's names, emails or phones), and never raise for "nothing found":
they return [] and let the pipeline report it. Network errors raise SourceError so the
pipeline can log them and fall back to the next source.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class SourceError(RuntimeError):
    """A source failed (network, quota, bad response). Message must never contain an API key."""


@dataclass
class DiscoveryQuery:
    text: str                                   # free-text query (web) or keywords (registries)
    country: str | None = None                  # ISO-3166 alpha-2, e.g. 'FR', 'GB', 'US'
    region: str | None = None                   # free text or registry code
    industry_codes: list[str] = field(default_factory=list)  # e.g. NAF ['41.20B'] or SIC ['41201']
    size_bands: list[str] = field(default_factory=list)      # normalised bands, see HEADCOUNT_BANDS
    limit: int = 10


HEADCOUNT_BANDS = ['1-9', '10-49', '50-249', '250-999', '1000+']


@dataclass
class CompanyHit:
    name: str
    source: str                                 # 'registry:fr', 'registry:uk', 'wikidata', 'web:ddg', 'web:tavily', 'github', ...
    url: str | None = None                      # page where it was found (evidence url)
    website: str | None = None                  # official website if the source knows it
    snippet: str = ''                           # genuine text from the source, never model-written
    title: str = ''
    legal_name: str | None = None
    registry_id: str | None = None
    country: str | None = None
    city: str | None = None
    headcount_band: str | None = None
    founded: str | None = None
    industry_code: str | None = None
    active: bool | None = None                  # False = closed / dissolved
    opted_out: bool = False                     # company refused commercial prospecting (e.g. FR opposition_diffusion_commerciale)
    is_directory: bool = False                  # the url is a directory/listicle/job board, not the company


class Source(Protocol):
    name: str

    def available(self) -> bool:
        """True if usable now (key present when needed, not in offline mode unless it has fixtures)."""

    def search(self, query: DiscoveryQuery) -> list[CompanyHit]:
        """Return hits; [] when nothing found; raise SourceError on failure."""
