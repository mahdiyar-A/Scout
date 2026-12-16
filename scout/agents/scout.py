import hashlib
import json
import re
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlparse
from pydantic import BaseModel
from scout.context import RunContext
from scout.llm import BudgetExceeded
from scout.schemas import Candidate, ProductProfile, Segment
from scout.tools.reader import read
from scout.tools.search import search


class Candidates(BaseModel):
    candidates: list[Candidate]


def _domain(url: str) -> str:
    return (urlparse(url).hostname or '').lower().removeprefix('www.')


def _directory(url: str) -> bool:
    domain = _domain(url)
    sites = ('wikipedia.org', 'linkedin.com', 'facebook.com', 'youtube.com', 'indeed.com', 'glassdoor.com', 'pagesjaunes.fr', 'societe.com')
    return not domain or any(domain == site or domain.endswith('.' + site) for site in sites)


def find_candidates(profile: ProductProfile, segments: list[Segment], ctx: RunContext, founder_url: str | None = None, never_suggest: list[str] | None = None) -> list[Candidate]:
    found: list[Candidate] = []
    own = _domain(founder_url or '')
    exclusions = [x.casefold() for x in (never_suggest or []) if x.strip()]
    prompt = (Path(__file__).resolve().parent.parent / 'prompts' / 'scout_extract.md').read_text(encoding='utf-8')
    search_exhausted = False
    for segment in segments:
        results_by_url = {}
        for query in segment.search_queries:
            ctx.log(f'Searching: {query}')
            try:
                results = search(query, ctx.trace, ctx.guard, cache=ctx.cache)
            except BudgetExceeded:
                search_exhausted = True
                break
            for result in results:
                if result.get('url'):
                    results_by_url.setdefault(result['url'], result)
        if not results_by_url:
            if search_exhausted:
                break
            continue
        payload = f'## PRODUCT PROFILE\n{profile.model_dump_json()}\n\n## SEGMENT\n{segment.model_dump_json()}\n\n## SEARCH RESULTS\n{json.dumps(list(results_by_url.values()), ensure_ascii=False)}'
        extracted = ctx.router.call_json('fast', prompt, payload, Candidates, ctx.trace, task='scout_extract')
        kept = 0
        for candidate in extracted.candidates:
            if kept >= 8:
                break
            candidate.segment_id = segment.id
            candidate.evidence = [e for e in candidate.evidence if e.url in results_by_url]
            for evidence in candidate.evidence:
                result = results_by_url[evidence.url]
                evidence.title = result.get('title', '')
                evidence.snippet = result.get('snippet', '')
            candidate.status, candidate.drop_reason = 'kept', None
            if not candidate.evidence:
                candidate.status, candidate.drop_reason = 'dropped', 'No evidence from search results'
            else:
                evidence_url = candidate.evidence[0].url
                if _directory(candidate.website):
                    alternatives = [e.url for e in candidate.evidence if not _directory(e.url)]
                    candidate.website = alternatives[0] if alternatives else candidate.website
                if _directory(candidate.website):
                    candidate.status, candidate.drop_reason = 'dropped', 'Directory or social site, not a company website'
                else:
                    page = read(candidate.website, ctx.trace, ctx.guard, ctx.cache)
                    ctx.log(f'Read {_domain(candidate.website)}')
                    if not page and _domain(candidate.website) != _domain(evidence_url) and not _directory(evidence_url):
                        candidate.website = evidence_url
                        page = read(candidate.website, ctx.trace, ctx.guard, ctx.cache)
                        ctx.log(f'Read {_domain(candidate.website)}')
                    tokens = [t.casefold() for t in re.findall(r'\w+', candidate.name) if len(t) >= 3]
                    if not page:
                        candidate.status, candidate.drop_reason = 'dropped', 'Website unreachable'
                    elif not any(t in page.casefold() for t in tokens):
                        candidate.status, candidate.drop_reason = 'dropped', 'Company name absent from website'
            candidate.domain = _domain(candidate.website)
            if candidate.status == 'kept' and own and candidate.domain == own:
                candidate.status, candidate.drop_reason = 'dropped', 'Founder website'
            if candidate.status == 'kept' and any(x in candidate.name.casefold() or candidate.name.casefold() in x for x in exclusions):
                candidate.status, candidate.drop_reason = 'dropped', 'Excluded by founder'
            if any((candidate.domain and candidate.domain == c.domain) or SequenceMatcher(None, candidate.name.casefold(), c.name.casefold()).ratio() > 0.88 for c in found):
                continue
            candidate.id = hashlib.sha256((candidate.domain + candidate.name.casefold()).encode()).hexdigest()[:12]
            found.append(candidate)
            if candidate.status == 'kept':
                kept += 1
                ctx.log(f'Kept {candidate.name}')
            else:
                ctx.log(f'Dropped {candidate.name}: {candidate.drop_reason}')
        if search_exhausted:
            break
    return found
