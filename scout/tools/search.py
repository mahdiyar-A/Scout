from scout.runenv import env, offline
import os
from scout.llm import BudgetGuard
from scout.schemas import RunTrace
from scout.tools.cache import Cache
from scout.sources.base import DiscoveryQuery
from scout.sources.registry import build_sources
from scout.sources.web import WebSearchCascade


def search(query: str, trace: RunTrace, guard: BudgetGuard, max_results: int = 8, cache: Cache | None = None) -> list[dict[str, str]]:
    guard.check('searches')
    trace.searches.append(query)
    if offline():
        from scout.mock_data import search_results
        return search_results(query)[:max_results]
    cache = cache or Cache()
    key = f'{max_results}:{query}'
    cached = cache.get('search', key)
    if cached is not None:
        return cached
    cascade = WebSearchCascade(build_sources(None, '')['web'])
    hits = cascade.search(DiscoveryQuery(text=query, limit=max_results))
    results = [{'title': hit.title, 'url': hit.url or '', 'snippet': hit.snippet, 'source': hit.source} for hit in hits]
    cache.set('search', key, results)
    return results
