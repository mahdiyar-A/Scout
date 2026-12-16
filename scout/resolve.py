"""Entity resolution: turn many raw CompanyHit records (registries, web, code hosts) into one record per real company.

Deterministic on purpose: no LLM decides whether two records are the same company.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from urllib.parse import urlparse

from scout.sources.base import CompanyHit

LEGAL_SUFFIXES = {
    'sa', 'sas', 'sasu', 'sarl', 'eurl', 'sci', 'snc', 'scop', 'selarl', 'selas', 'scp',  # FR
    'gmbh', 'ag', 'kg', 'ug', 'ohg',  # DE
    'ltd', 'limited', 'plc', 'llp', 'llc', 'inc', 'incorporated', 'corp', 'corporation', 'co', 'company',
    'bv', 'nv', 'srl', 'spa', 'sl', 'oy', 'ab', 'as', 'aps', 'pty',
}
FILLER = {'the', 'le', 'la', 'les', 'l', 'et', 'and', 'de', 'des', 'du', 'd', '&'}
GENERIC_WORDS = {'maison', 'maisons', 'individuelles', 'construction', 'constructions', 'batiment', 'batiments', 'travaux', 'publics',
                 'services', 'service', 'france', 'entreprise', 'societe', 'company', 'solutions', 'conseil', 'consulting', 'international',
                 'industries', 'industrie', 'transport', 'transports', 'logistique', 'immobilier', 'agence', 'cabinet', 'centre'}
GROUP_WORDS = {'groupe', 'group', 'holding', 'holdings'}
TWO_PART_TLDS = {'co.uk', 'org.uk', 'ac.uk', 'gov.uk', 'com.au', 'co.nz', 'co.jp', 'com.br', 'co.za', 'com.mx', 'co.in'}


def strip_accents(text: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))


def name_tokens(name: str) -> list[str]:
    text = strip_accents(name or '').casefold()
    text = re.sub(r'\(.*?\)', ' ', text)            # "ACME (ACME BTP)" -> "acme"
    words = re.findall(r'[a-z0-9]+', text)
    return [w for w in words if w not in LEGAL_SUFFIXES and w not in FILLER]


def normalize_name(name: str) -> str:
    return ' '.join(name_tokens(name))


def core_name(name: str) -> str:
    """Normalised name without group words: 'Groupe Pierreval Construction SAS' -> 'pierreval construction'."""
    return ' '.join(t for t in name_tokens(name) if t not in GROUP_WORDS)


def registrable_domain(url_or_host: str | None) -> str | None:
    if not url_or_host:
        return None
    host = urlparse(url_or_host if '//' in url_or_host else '//' + url_or_host).hostname or ''
    host = host.casefold().rstrip('.')
    if host.startswith('www.'):
        host = host[4:]
    parts = host.split('.')
    if len(parts) < 2:
        return host or None
    keep = 3 if '.'.join(parts[-2:]) in TWO_PART_TLDS and len(parts) >= 3 else 2
    return '.'.join(parts[-keep:])


def name_similarity(a: str, b: str) -> float:
    na, nb = core_name(a), core_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ta, tb = set(na.split()), set(nb.split())
    jaccard = len(ta & tb) / len(ta | tb)
    return max(SequenceMatcher(None, na, nb).ratio(), jaccard)


def domain_matches_name(domain: str | None, name: str) -> float:
    """How plausible it is that `domain` is the official site of `name` (0..1)."""
    if not domain:
        return 0.0
    label = re.sub(r'[^a-z0-9]', '', domain.split('.')[0])
    tokens = [t for t in core_name(name).split() if len(t) >= 3]
    if not label or not tokens:
        return 0.0
    joined = ''.join(tokens)
    if label == joined or joined.startswith(label) and len(label) >= 5:
        return 1.0
    acronym = ''.join(t[0] for t in core_name(name).split())
    if len(acronym) >= 3 and label.startswith(acronym):
        return 0.7
    hits = sum(1 for t in tokens if t in label)
    score = min(1.0, hits / len(tokens)) * 0.9
    distinctive = [t for t in tokens if len(t) >= 5 and t not in GENERIC_WORDS]
    if distinctive and distinctive[0] in label:
        score = max(score, 0.7)  # 'Vivialys Maisons Individuelles' -> groupevivialys.com
    return score


@dataclass
class ResolvedCompany:
    name: str
    hits: list[CompanyHit] = field(default_factory=list)
    website: str | None = None
    domain: str | None = None
    legal_name: str | None = None
    registry_id: str | None = None
    country: str | None = None
    city: str | None = None
    headcount_band: str | None = None
    founded: str | None = None
    industry_code: str | None = None
    active: bool | None = None
    opted_out: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def sources(self) -> list[str]:
        return sorted({h.source for h in self.hits})


def _same_entity(a: ResolvedCompany, b: CompanyHit) -> bool:
    if a.registry_id and b.registry_id:
        return a.registry_id == b.registry_id
    # only a confirmed company website identifies a company; an article url is shared by many companies
    b_domain = registrable_domain(b.website) if b.website and not b.is_directory else None
    if a.domain and b_domain and a.domain == b_domain:
        return True
    sim = name_similarity(a.name, b.name)
    if sim >= 0.92:
        # same name but clearly different cities -> different companies (e.g. franchisees)
        if a.city and b.city and normalize_name(a.city) != normalize_name(b.city):
            return False
        return True
    return False


def _absorb(c: ResolvedCompany, h: CompanyHit) -> None:
    c.hits.append(h)
    for attr in ('legal_name', 'registry_id', 'country', 'city', 'headcount_band', 'founded', 'industry_code'):
        if getattr(c, attr) is None and getattr(h, attr) is not None:
            setattr(c, attr, getattr(h, attr))
    if h.active is False:
        c.active = False
    elif c.active is None and h.active is not None:
        c.active = h.active
    c.opted_out = c.opted_out or h.opted_out
    if not c.website:
        site = h.website
        if site:
            c.website, c.domain = site, registrable_domain(site)
    # prefer the registry's clean trade name when a web title was used first
    if h.source.startswith('registry') and h.name:
        c.name = h.name


def resolve(hits: list[CompanyHit]) -> list[ResolvedCompany]:
    """Cluster hits into companies. Order is stable (first seen first)."""
    companies: list[ResolvedCompany] = []
    for h in hits:
        if not h.name or not core_name(h.name):
            continue
        match = next((c for c in companies if _same_entity(c, h)), None)
        if match is None:
            match = ResolvedCompany(name=h.name)
            companies.append(match)
        _absorb(match, h)
    _flag_groups(companies)
    return companies


def _flag_groups(companies: list[ResolvedCompany]) -> None:
    """Mark likely parent/subsidiary pairs instead of merging them ('Groupe X' vs 'X Lyon')."""
    for i, a in enumerate(companies):
        for b in companies[i + 1:]:
            ca, cb = core_name(a.name), core_name(b.name)
            if not ca or not cb or ca == cb:
                continue
            short, long_ = sorted((ca, cb), key=len)
            if len(short) >= 4 and (long_.startswith(short + ' ') or long_.endswith(' ' + short)):
                a.notes.append(f'Possibly related to {b.name} (group or branch)')
                b.notes.append(f'Possibly related to {a.name} (group or branch)')
