import json
import re
import hashlib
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

def find_candidates(profile: ProductProfile, segments: list[Segment], ctx: RunContext, founder_url: str | None = None, never_suggest: list[str] | None = None) -> list[Candidate]:
    found: list[Candidate] = []
    own = (urlparse(founder_url or '').hostname or '').lower().removeprefix('www.')
    exclusions = [x.casefold() for x in (never_suggest or []) if x.strip()]
    def run(widen: bool) -> None:
        for segment in segments:
            for query in segment.search_queries:
                if widen:
                    query = re.sub(r'\b(france|français|française|paris)\b', '', query, flags=re.I).strip()
                try:
                    results = search(query, ctx.trace, ctx.guard, cache=ctx.cache)
                    payload = json.dumps({'segment': segment.model_dump(), 'results': results}, ensure_ascii=False)
                    extracted = ctx.router.call_json('fast', Path('scout/prompts/scout_extract.md').read_text(encoding='utf-8'), payload, Candidates, ctx.trace, task='scout_extract')
                    result_urls = {r['url'] for r in results}
                    for candidate in extracted.candidates:
                        candidate.segment_id = segment.id
                        candidate.domain = (urlparse(candidate.website).hostname or candidate.domain).lower().removeprefix('www.')
                        if any(candidate.domain == c.domain or SequenceMatcher(None, candidate.name.casefold(), c.name.casefold()).ratio() > 0.88 for c in found):
                            continue
                        candidate.id = hashlib.sha256((candidate.domain + candidate.name.casefold()).encode()).hexdigest()[:12]
                        candidate.evidence = [e for e in candidate.evidence if e.url in result_urls and any(e.snippet in r['snippet'] and e.url == r['url'] for r in results)]
                        if not candidate.evidence:
                            candidate.status, candidate.drop_reason = 'dropped', 'No evidence from search results'
                        elif own and candidate.domain == own:
                            candidate.status, candidate.drop_reason = 'dropped', 'Founder website'
                        elif any(x in candidate.name.casefold() or candidate.name.casefold() in x for x in exclusions):
                            candidate.status, candidate.drop_reason = 'dropped', 'Excluded by founder'
                        else:
                            page = read(candidate.website, ctx.trace, ctx.guard, ctx.cache)
                            tokens = [t.casefold() for t in re.findall(r'\w+', candidate.name) if len(t) >= 3]
                            if not page:
                                candidate.status, candidate.drop_reason = 'dropped', 'Website unreachable'
                            elif not any(t in page.casefold() for t in tokens):
                                candidate.status, candidate.drop_reason = 'dropped', 'Company name absent from website'
                        found.append(candidate)
                        ctx.log(f'{candidate.name}: {candidate.status}')
                except BudgetExceeded:
                    return
    run(False)
    if not any(c.status == 'kept' for c in found):
        run(True)
    return found
