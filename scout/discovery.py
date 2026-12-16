"""Deep discovery engine: many free sources -> one verified, de-duplicated candidate list per segment.

Pipeline per segment:
 1. Registry pass   official company registers (FR SIRENE, Wikidata) filtered by industry code, size, region
 2. Web pass        the segment's queries through the free web-search cascade; an LLM only *extracts names*
 3. Code pass       GitHub orgs, only for software segments
 4. Resolve         deterministic entity resolution (scout.resolve), never an LLM
 5. Filter          closed companies, opted-out companies, founder's own site, "never suggest", directories
 6. Website         find the official site for registry-only companies (search + domain/name match)
 7. Verify          site is public, alive, not parked, and names the company (scout.verify)
 8. Prioritise      deterministic prior so the judge's budget goes to the most plausible companies

Every drop keeps a human-readable reason; the founder sees them in Checkpoint B.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel

from scout.context import RunContext
from scout.llm import BudgetExceeded
from scout.resolve import ResolvedCompany, core_name, domain_matches_name, registrable_domain, resolve
from scout.schemas import Candidate, Evidence, ProductProfile, Segment
from scout.sources._common import clean_text
from scout.sources.base import HEADCOUNT_BANDS, CompanyHit, DiscoveryQuery, SourceError
from scout.tools.reader import read
from scout.tools.search import search
from scout.verify import UNTRUSTED_RULE, fence, headcount_band_from_text, is_safe_public_url, looks_parked, name_on_page

COUNTRY_CODES = {
    'france': 'FR', 'french': 'FR', 'fr': 'FR', 'united kingdom': 'GB', 'uk': 'GB', 'england': 'GB', 'britain': 'GB',
    'germany': 'DE', 'allemagne': 'DE', 'spain': 'ES', 'espagne': 'ES', 'italy': 'IT', 'italie': 'IT', 'belgium': 'BE',
    'belgique': 'BE', 'switzerland': 'CH', 'suisse': 'CH', 'netherlands': 'NL', 'usa': 'US', 'united states': 'US',
    'us': 'US', 'canada': 'CA', 'ireland': 'IE', 'portugal': 'PT', 'luxembourg': 'LU', 'morocco': 'MA', 'maroc': 'MA',
}
MAX_KEPT_PER_SEGMENT = 8
PERSONAL_PAGE = re.compile(r'linkedin\.com/(in|pub)/|facebook\.com/(?!pages/)[^/]+/?$|instagram\.com/|twitter\.com/|x\.com/|/author/|/profile/', re.I)
MAX_WEBSITE_LOOKUPS = 6


class ExtractedName(BaseModel):
    name: str
    website: str | None = None
    evidence_urls: list[str] = []


class ExtractedNames(BaseModel):
    companies: list[ExtractedName] = []


def country_code(*texts: str | None) -> str | None:
    for text in texts:
        if not text:
            continue
        low = text.casefold()
        for word, code in COUNTRY_CODES.items():
            if re.search(r'\b' + re.escape(word) + r'\b', low):
                return code
    return None


def size_bands(text: str | None) -> list[str]:
    """'50-500 employees' -> ['50-249', '250-999']; 'SMB'/'PME' -> small bands."""
    if not text:
        return []
    low = text.casefold()
    if re.search(r'\b(smb|sme|pme|tpe|small)\b', low):
        return ['10-49', '50-249']
    if re.search(r'\b(enterprise|large|grand(e)?s? (entreprises|comptes)|eti)\b', low):
        return ['250-999', '1000+']
    nums = [int(n.replace(' ', '')) for n in re.findall(r'\d[\d ]*', low) if n.strip()]
    if not nums:
        return []
    lo, hi = min(nums), max(nums) if len(nums) > 1 else max(nums) * 4
    bounds = {'1-9': (1, 9), '10-49': (10, 49), '50-249': (50, 249), '250-999': (250, 999), '1000+': (1000, 10**9)}
    return [b for b in HEADCOUNT_BANDS if bounds[b][0] <= hi and bounds[b][1] >= lo]


def _sources(ctx: RunContext, country: str | None, sector_hint: str) -> dict:
    try:
        from scout.sources.registry import build_sources
        return build_sources(country, sector_hint)
    except ImportError:  # sources package not present yet
        return {'registry': [], 'web': [], 'code': []}


def _run_source(source, query: DiscoveryQuery, ctx: RunContext) -> list[CompanyHit]:
    try:
        if not source.available():
            return []
        ctx.guard.check('searches')
        ctx.trace.searches.append(f'{source.name}: {query.text}')
        hits = source.search(query)
        ctx.log(f'{source.name}: {len(hits)} result(s) for "{query.text}"')
        return hits
    except BudgetExceeded:
        raise
    except SourceError as exc:
        ctx.log(f'{source.name} unavailable ({exc}); trying the next source')
        return []
    except Exception as exc:  # a broken source must never break the run
        ctx.log(f'{source.name} failed ({type(exc).__name__}); trying the next source')
        return []


def _web_hits(profile: ProductProfile, segment: Segment, ctx: RunContext) -> list[CompanyHit]:
    """Run the segment's queries, then let the LLM extract company names (only names, quotes stay genuine)."""
    from scout.sources.web import is_directory  # local import: provided by the sources package
    results: dict[str, dict] = {}
    for query in segment.search_queries[:6]:
        ctx.log(f'Searching the web: {query}')
        try:
            for r in search(query, ctx.trace, ctx.guard, cache=ctx.cache):
                if r.get('url'):
                    results.setdefault(r['url'], r)
        except BudgetExceeded:
            ctx.log('Search budget reached; continuing with what was found')
            break
        except Exception as exc:
            ctx.log(f'Search failed ({type(exc).__name__}); continuing')
    if not results:
        return []
    listing = [{'url': u, 'title': r.get('title', ''), 'snippet': r.get('snippet', '')} for u, r in results.items()]
    prompt = (Path(__file__).resolve().parent / 'prompts' / 'discovery_extract.md').read_text(encoding='utf-8')
    payload = (f'{UNTRUSTED_RULE}\n\n## PRODUCT PROFILE\n{profile.model_dump_json()}\n\n## SEGMENT\n{segment.model_dump_json()}\n\n'
               f'## SEARCH RESULTS\n{fence(json.dumps(listing, ensure_ascii=False, indent=1), "SEARCH RESULTS")}\n\n'
               'Return JSON {"companies": [{"name", "website", "evidence_urls"}]} with only real companies that could buy; '
               'evidence_urls must be urls from the list above.')
    try:
        extracted = ctx.router.call_json('fast', prompt, payload, ExtractedNames, ctx.trace, task='discovery_extract')
    except BudgetExceeded:
        raise
    except Exception as exc:
        ctx.log(f'Could not read the search results ({type(exc).__name__}); keeping registry results only')
        return []
    hits: list[CompanyHit] = []
    for item in extracted.companies:
        urls = [u for u in item.evidence_urls if u in results]
        if not urls:
            continue  # the model pointed at a url we never saw: not evidence
        r = results[urls[0]]
        website = _plausible_website(item.name, item.website, urls, results, is_directory)
        hits.append(CompanyHit(name=item.name, source=r.get('source', 'web'), url=urls[0], title=r.get('title', ''),
                               snippet=r.get('snippet', ''), website=website, is_directory=is_directory(urls[0])))
    return hits


def _root(url: str) -> str:
    m = re.match(r'https?://[^/]+', url)
    return m.group(0) + '/' if m else url


def _plausible_website(name: str, proposed: str | None, urls: list[str], results: dict, is_directory) -> str | None:
    """A site counts as the company's own only if its domain looks like the name, or a result on that
    domain names the company in its title. Articles and listicles never become a company's website."""
    options = ([proposed] if proposed else []) + urls
    for url in options:
        if not url or not is_safe_public_url(url) or is_directory(url):
            continue
        domain = registrable_domain(url)
        if domain_matches_name(domain, name) >= 0.6:
            return _root(url)
        titled = [u for u, r in results.items() if registrable_domain(u) == domain and name.casefold() in (r.get('title') or '').casefold()[:60]
                  and re.match(r'https?://[^/]+/?$', u)]
        if titled:
            return _root(url)
    return None


def _find_website(company: ResolvedCompany, ctx: RunContext) -> None:
    from scout.sources.web import is_directory
    query = f'{company.name} {company.city or ""} site officiel'.strip()
    try:
        results = search(query, ctx.trace, ctx.guard, max_results=6, cache=ctx.cache)
    except BudgetExceeded:
        raise
    except Exception:
        return
    best, best_score = None, 0.0
    for r in results:
        url = r.get('url') or ''
        if is_directory(url) or not is_safe_public_url(url):
            continue
        score = domain_matches_name(registrable_domain(url), company.name)
        if score > best_score:
            best, best_score = r, score
    if best and best_score >= 0.6:
        company.website = _root(best['url'])
        company.domain = registrable_domain(company.website)
        company.hits.append(CompanyHit(name=company.name, source=best.get('source', 'web'), url=best['url'],
                                       title=best.get('title', ''), snippet=best.get('snippet', '')))
        company.notes.append(f'Website matched by name ({best_score:.0%} domain match)')


def _verify(company: ResolvedCompany, ctx: RunContext) -> tuple[bool, str | None, str | None]:
    """Returns (ok, drop_reason, page_text)."""
    if not company.website:
        if company.registry_id:
            return True, None, None  # real registered company without a site: keep, flagged as registry-only
        if company.hits and all(h.is_directory for h in company.hits):
            return False, 'Only found on directory or social sites, no company website', None
        return False, 'No website and no registry record: could not confirm it exists', None
    if not is_safe_public_url(company.website):
        return False, 'Website address is not a public web address', None
    page = read(company.website, ctx.trace, ctx.guard, ctx.cache)
    ctx.log(f'Read {company.domain}')
    if not page:
        if company.registry_id:
            company.notes.append('Website did not load; kept because it is in the official register')
            company.website, company.domain = None, None
            return True, None, None
        return False, 'Website unreachable', None
    if looks_parked(page):
        return False, 'Website looks parked or for sale', None
    if not name_on_page(company.name, page) and not (company.legal_name and name_on_page(company.legal_name, page)):
        if company.registry_id:
            company.notes.append('Website did not name the company; registry record kept, website removed')
            company.website, company.domain = None, None
            return True, None, None
        return False, 'Company name absent from its website', None
    if not company.headcount_band:
        company.headcount_band = headcount_band_from_text(page)
    return True, None, page


def _prior(company: ResolvedCompany, bands: list[str], country: str | None) -> float:
    """Deterministic plausibility used only to spend the judge budget well (not shown as the fit score)."""
    p = 0.0
    p += 2.0 if company.registry_id else 0.0
    p += 1.5 if company.website else 0.0
    p += 1.0 * min(3, len(company.sources))
    if bands and company.headcount_band:
        p += 2.0 if company.headcount_band in bands else -2.0
    if country and company.country:
        p += 1.0 if company.country == country else -3.0
    return p


def _to_candidate(company: ResolvedCompany, segment: Segment, page: str | None) -> Candidate:
    evidence: list[Evidence] = []
    seen: set[str] = set()
    for h in company.hits:
        if not h.url or h.url in seen or (not h.snippet and not h.title) or PERSONAL_PAGE.search(h.url):
            continue  # personal profile pages are never evidence (GDPR: organisations only)
        seen.add(h.url)
        evidence.append(Evidence(source_id=f'e{len(evidence) + 1}', url=h.url, title=clean_text(h.title or h.name),
                                 snippet=clean_text(h.snippet or h.title)))
    if page and company.website and company.website not in seen:
        excerpt = re.sub(r'\s+', ' ', page)[:400]
        evidence.append(Evidence(source_id=f'e{len(evidence) + 1}', url=company.website, title=f'{company.name} website', snippet=excerpt))
    domain = company.domain or ''
    key = company.registry_id or domain or core_name(company.name)
    checks = [f'Found by: {", ".join(company.sources)}']
    checks.append('Official register: yes' if company.registry_id else 'Official register: not checked or not found')
    checks.append('Website verified (loads and names the company)' if page else 'No verified website')
    checks += company.notes
    return Candidate(
        id=hashlib.sha256(key.encode()).hexdigest()[:12], name=company.name, website=company.website or '',
        domain=domain, country=company.country or 'unknown', size_hint=company.headcount_band or 'unknown',
        segment_id=segment.id, evidence=evidence, legal_name=company.legal_name, registry_id=company.registry_id,
        city=company.city, headcount_band=company.headcount_band, founded=company.founded,
        industry_code=company.industry_code, sources=company.sources, verification=checks)


def _dropped(company: ResolvedCompany, segment: Segment, reason: str) -> Candidate:
    c = _to_candidate(company, segment, None)
    c.status, c.drop_reason = 'dropped', reason
    return c


def discover(profile: ProductProfile, segment: Segment, ctx: RunContext, constraints: dict | None = None,
             founder_url: str | None = None, never_suggest: list[str] | None = None,
             already: set[str] | None = None) -> list[Candidate]:
    constraints = constraints or {}
    country = country_code(constraints.get('target_country'), profile.geography)
    bands = size_bands(constraints.get('company_size'))
    sector_text = ' '.join([segment.name, segment.why, segment.playbook or '', profile.one_liner])
    srcs = _sources(ctx, country, sector_text)
    hits: list[CompanyHit] = []
    try:
        try:
            from scout.sources.registry_fr import naf_codes_for
            codes = naf_codes_for(segment.name) or naf_codes_for(' '.join([segment.playbook or '', *segment.search_queries[:3]]))
        except ImportError:
            codes = []
        reg_query = DiscoveryQuery(text=' '.join(core_name(segment.name).split()[:4]), country=country,
                                   industry_codes=codes, size_bands=bands, limit=40)
        for source in srcs.get('registry', []):
            hits += _run_source(source, reg_query, ctx)
        for source in srcs.get('code', []):
            hits += _run_source(source, DiscoveryQuery(text=segment.name, country=country, limit=8), ctx)
        hits += _web_hits(profile, segment, ctx)
    except BudgetExceeded:
        ctx.log('Free-tier budget reached during discovery; using what was found so far')

    companies = resolve(hits)
    own = registrable_domain(founder_url)
    banned = [core_name(x) for x in (never_suggest or []) if core_name(x)]
    already = already if already is not None else set()
    out: list[Candidate] = []
    lookups = 0
    ranked = sorted(companies, key=lambda c: -_prior(c, bands, country))
    kept = 0
    opted_out = 0
    for company in ranked:
        cname = core_name(company.name)
        if cname in already or (company.domain and company.domain in already):
            continue  # same company already found for another segment
        reason = None
        if company.active is False:
            reason = 'Closed or dissolved (official register)'
        elif company.opted_out:
            opted_out += 1  # listed in the register as refusing commercial prospecting: never shown
            continue
        elif own and company.domain == own:
            reason = "Founder's own website"
        elif any(b and (b in cname or cname in b) for b in banned):
            reason = 'On your "never suggest" list'
        elif country and company.country and company.country != country:
            reason = f'Outside the target country ({company.country})'
        elif kept >= MAX_KEPT_PER_SEGMENT:
            continue  # shortlist full: lower-priority companies are simply not shown
        if reason:
            out.append(_dropped(company, segment, reason))
            continue
        try:
            if not company.website and lookups < MAX_WEBSITE_LOOKUPS:
                lookups += 1
                _find_website(company, ctx)
            ok, why, page = _verify(company, ctx)
        except BudgetExceeded:
            out.append(_dropped(company, segment, 'Not checked: free-tier budget for this run was used up'))
            continue
        if not ok:
            out.append(_dropped(company, segment, why or 'Could not verify'))
            continue
        cand = _to_candidate(company, segment, page)
        if not cand.evidence:
            out.append(_dropped(company, segment, 'No public evidence to show you'))
            continue
        out.append(cand)
        already.add(cname)
        if company.domain:
            already.add(company.domain)
        kept += 1
        ctx.log(f'Kept {company.name} ({", ".join(company.sources)})')
    if opted_out:
        ctx.log(f'{opted_out} registered companies skipped: they refuse commercial prospecting in the official register')
    if kept == 0:
        ctx.log(f'No verifiable companies found for "{segment.name}". Try a broader segment, another region, or check the spelling.')
    return out
