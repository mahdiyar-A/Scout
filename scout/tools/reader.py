import os
import re
import httpx
from scout.llm import BudgetGuard
from scout.schemas import RunTrace
from scout.tools.cache import Cache

def read(url: str, trace: RunTrace, guard: BudgetGuard, cache: Cache | None = None) -> str | None:
    guard.check('pages')
    trace.pages.append(url)
    if os.getenv('SCOUT_PROVIDER_OVERRIDE') == 'mock' or os.getenv('SCOUT_OFFLINE') == '1':
        from scout.mock_data import page_text
        return page_text(url)
    cache = cache or Cache()
    cached = cache.get('page', url)
    if cached is not None:
        return cached
    text = None
    try:
        headers = {'Authorization': 'Bearer ' + os.environ['JINA_API_KEY']} if os.getenv('JINA_API_KEY') else {}
        response = httpx.get('https://r.jina.ai/' + url, headers=headers, timeout=20, follow_redirects=True)
        response.raise_for_status()
        text = response.text
    except httpx.HTTPError:
        try:
            import trafilatura
            response = httpx.get(url, timeout=20, follow_redirects=True)
            response.raise_for_status()
            text = trafilatura.extract(response.text)
        except httpx.HTTPError:
            return None
    if not text:
        return None
    text = re.sub(r'\n{3,}', '\n\n', text).strip()[:guard.budgets['page_token_limit'] * 4]
    cache.set('page', url, text)
    return text
