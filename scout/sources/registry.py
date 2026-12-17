import re
from scout.sources.registry_fr import FrenchRegistrySource
from scout.sources.registry_uk import UKRegistrySource
from scout.sources.wikidata import WikidataSource
from scout.sources.github_orgs import GitHubOrgSource
from scout.sources.web import ExaSource, TavilySource, FirecrawlSource, BraveSource, DuckDuckGoSource


def build_sources(country: str | None, sector_hint: str) -> dict:
    # Wikidata's label search is slow and matches names, not industries; it stays available for name lookups only.
    country_code = (country or '').upper()
    registry = (
        [FrenchRegistrySource()] if country_code == 'FR'
        else [UKRegistrySource()] if country_code == 'GB'
        else []
    )
    web = [source for source in (ExaSource(), TavilySource(), FirecrawlSource(), BraveSource()) if source.available()] + [DuckDuckGoSource()]
    code = [GitHubOrgSource()] if re.search(r'\b(software|saas|developer|api|tech)\b', sector_hint, re.I) else []
    return {'registry': registry, 'web': web, 'code': code}
