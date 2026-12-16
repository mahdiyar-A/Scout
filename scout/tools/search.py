import os
import httpx
from scout.llm import BudgetGuard
from scout.schemas import RunTrace
from scout.tools.cache import Cache

def search(query: str, trace: RunTrace, guard: BudgetGuard, max_results: int = 8, cache: Cache | None = None) -> list[dict[str, str]]:
    guard.check('searches')
    trace.searches.append(query)
    if os.getenv('SCOUT_PROVIDER_OVERRIDE') == 'mock' or os.getenv('SCOUT_OFFLINE') == '1':
        from scout.mock_data import search_results
        return search_results(query)[:max_results]
    cache = cache or Cache()
    key = f'{max_results}:{query}'
    cached = cache.get('search', key)
    if cached is not None:
        return cached
    if os.getenv('TAVILY_API_KEY'):
        response = httpx.post('https://api.tavily.com/search', json={'api_key': os.environ['TAVILY_API_KEY'], 'query': query, 'max_results': max_results}, timeout=20)
        response.raise_for_status()
        results = [{'title': x.get('title', ''), 'url': x.get('url', ''), 'snippet': x.get('content', '')} for x in response.json().get('results', [])]
    else:
        from ddgs import DDGS
        results = [{'title': x.get('title', ''), 'url': x.get('href', ''), 'snippet': x.get('body', '')} for x in DDGS().text(query, max_results=max_results)]
    cache.set('search', key, results)
    return results
