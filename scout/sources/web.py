from __future__ import annotations

from scout.runenv import env, offline as _offline
import os
import re
from urllib.parse import urlsplit
from scout.sources.base import CompanyHit, DiscoveryQuery, SourceError
from scout.sources._common import clean_text, offline, rate_limit, request

DIRECTORY_DOMAINS = {'dnb.com', 'arxo.ai', 'datalegal.fr', 'annuaire-entreprises.data.gouv.fr', 'data.gouv.fr', 'bing.com', 'google.com', 'duckduckgo.com', 'doubleclick.net', 'societe.ninja', 'entreprises.lefigaro.fr', 'lefigaro.fr', 'corporama.com', 'infonet.fr', 'score3.fr', 'b-reputation.com', 'annuaire-mairie.fr', 'mappy.com', 'cylex.fr', 'hoodspot.fr', '118712.fr', 'justacote.com', 'opencorporates.com', 'zoominfo.com', 'rocketreach.co', 'apollo.io', 'lusha.com', 'dealroom.co', 'pitchbook.com', 'owler.com', 'bloomberg.com', 'leboncoin.fr', 'seloger.com', 'apec.fr', 'cadremploi.fr', 'monster.fr', 'meteojob.com', 'jobteaser.com', 'wikipedia.org','wikipedia.org', 'linkedin.com', 'facebook.com', 'instagram.com', 'x.com', 'twitter.com', 'youtube.com', 'indeed.com', 'indeed.fr', 'glassdoor.com', 'glassdoor.fr', 'welcometothejungle.com', 'hellowork.com', 'francetravail.fr', 'jooble.org', 'pagesjaunes.fr', 'societe.com', 'pappers.fr', 'verif.com', 'manageo.fr', 'infogreffe.fr', 'kompass.com', 'europages.com', 'europages.fr', 'yelp.com', 'tripadvisor.com', 'tripadvisor.fr', 'crunchbase.com', 'g2.com', 'capterra.com', 'trustpilot.com', 'medium.com', 'reddit.com', 'quora.com', 'amazon.com', 'amazon.fr', 'github.com'}


def is_directory(url: str) -> bool:
    host = (urlsplit(url).hostname or '').lower().rstrip('.')
    return any(host == domain or host.endswith('.' + domain) for domain in DIRECTORY_DOMAINS)


def clean_title(title: str) -> str:
    title = clean_text(title)
    title = re.split(r'\s+[|–—]\s+|\s+-\s+', title, maxsplit=1)[0]
    return title.strip()


def _hit(name, url, snippet, source):
    url = str(url or '')
    parsed = urlsplit(url)
    directory = is_directory(url)
    homepage = f'{parsed.scheme}://{parsed.netloc}' if parsed.scheme in ('http', 'https') and parsed.netloc and not directory else None
    title = clean_text(name)
    return CompanyHit(name=clean_title(title), source=source, title=title, url=url, snippet=clean_text(snippet), website=homepage, is_directory=directory)


class _WebSource:
    key = None
    def available(self):
        return not offline() and (not self.key or bool(env(self.key)))

    def search(self, query):
        if not self.available() or query.limit <= 0:
            return []
        return self._search(query)


class DuckDuckGoSource(_WebSource):
    name = 'web:ddg'
    def _search(self, query):
        rate_limit(self.name)
        try:
            from ddgs import DDGS
            with DDGS(timeout=15) as ddgs:
                results = list(ddgs.text(query.text, max_results=query.limit))
            return [_hit(x.get('title'), x.get('href'), x.get('body'), self.name) for x in results]
        except Exception:
            raise SourceError(f'{self.name}: 0') from None


class TavilySource(_WebSource):
    name = 'web:tavily'
    key = 'TAVILY_API_KEY'
    def _search(self, query):
        data = request(self.name, 'POST', 'https://api.tavily.com/search', json={'api_key': env(self.key), 'query': query.text, 'max_results': query.limit})
        return [_hit(x.get('title'), x.get('url'), x.get('content'), self.name) for x in data.get('results', [])]


class ExaSource(_WebSource):
    name = 'web:exa'
    key = 'EXA_API_KEY'
    def _search(self, query):
        data = request(self.name, 'POST', 'https://api.exa.ai/search', headers={'x-api-key': env(self.key)}, json={'query': query.text, 'numResults': query.limit, 'type': 'auto', 'contents': {'text': {'maxCharacters': 800}}})
        return [_hit(x.get('title'), x.get('url'), x.get('text'), self.name) for x in data.get('results', [])]


class FirecrawlSource(_WebSource):
    name = 'web:firecrawl'
    key = 'FIRECRAWL_API_KEY'
    def _search(self, query):
        data = request(self.name, 'POST', 'https://api.firecrawl.dev/v2/search', headers={'Authorization': 'Bearer ' + env(self.key)}, json={'query': query.text, 'limit': query.limit})
        return [_hit(x.get('title'), x.get('url'), x.get('description') or x.get('markdown'), self.name) for x in (data.get('data') or {}).get('web', [])]


class BraveSource(_WebSource):
    name = 'web:brave'
    key = 'BRAVE_API_KEY'
    def _search(self, query):
        data = request(self.name, 'GET', 'https://api.search.brave.com/res/v1/web/search', headers={'X-Subscription-Token': env(self.key)}, params={'q': query.text, 'count': min(20, query.limit)})
        return [_hit(x.get('title'), x.get('url'), x.get('description'), self.name) for x in (data.get('web') or {}).get('results', [])]


class WebSearchCascade:
    name = 'web:cascade'
    def __init__(self, sources):
        self.sources = sources
        self.answering_sources = []

    def available(self):
        return any(source.available() for source in self.sources)

    def search(self, query: DiscoveryQuery):
        self.answering_sources = []
        if query.limit <= 0:
            return []
        hits, seen = [], set()
        for source in self.sources:
            if not source.available():
                continue
            try:
                results = source.search(query)
            except SourceError:
                continue
            if results:
                self.answering_sources.append(source.name)
            for hit in results:
                if not hit.url or hit.url in seen:
                    continue
                seen.add(hit.url)
                hits.append(hit)
                if len(hits) >= query.limit:
                    return hits
        return hits

