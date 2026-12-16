import re
from urllib.parse import urljoin

import httpx

from scout.llm import BudgetGuard
from scout.runenv import env, offline
from scout.schemas import RunTrace
from scout.tools.cache import Cache
from scout.verify import is_safe_public_url

MAX_BYTES = 2_000_000
MAX_REDIRECTS = 4


def _resolves_public(url: str) -> bool:
    import ipaddress
    import socket
    from urllib.parse import urlparse
    host = urlparse(url).hostname or ''
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    return all(ipaddress.ip_address(info[4][0].split('%')[0]).is_global for info in infos)


def _direct_fetch(url: str) -> str | None:
    """Fetch a public page ourselves, re-checking every redirect hop (no internal addresses), size-capped."""
    for _ in range(MAX_REDIRECTS + 1):
        if not is_safe_public_url(url) or not _resolves_public(url):
            return None
        with httpx.stream('GET', url, timeout=20, follow_redirects=False, headers={'User-Agent': 'ScoutBot/1.0 (research prototype)'}) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers.get('location', ''))
                continue
            if response.status_code >= 400 or 'html' not in response.headers.get('content-type', 'text/html'):
                return None
            body = b''
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    break
            import trafilatura
            return trafilatura.extract(body.decode(response.encoding or 'utf-8', errors='replace'))
    return None


def read(url: str, trace: RunTrace, guard: BudgetGuard, cache: Cache | None = None) -> str | None:
    if not is_safe_public_url(url):
        return None  # never spend budget on, or fetch, a non-public address
    guard.check('pages')
    trace.pages.append(url)
    if offline():
        from scout.mock_data import page_text
        return page_text(url)
    cache = cache or Cache()
    cached = cache.get('page', url)
    if cached is not None:
        return cached
    text = None
    try:
        key = env('JINA_API_KEY')
        headers = {'Authorization': 'Bearer ' + key} if key else {}
        response = httpx.get('https://r.jina.ai/' + url, headers=headers, timeout=20, follow_redirects=True)
        response.raise_for_status()
        text = response.text[:MAX_BYTES]
    except httpx.HTTPError:
        try:
            text = _direct_fetch(url)
        except httpx.HTTPError:
            return None
    if not text:
        return None
    text = re.sub(r'\n{3,}', '\n\n', text).strip()[:guard.budgets['page_token_limit'] * 4]
    cache.set('page', url, text)
    return text
