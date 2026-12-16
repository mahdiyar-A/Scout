from __future__ import annotations

import json
from pathlib import Path
from scout.sources.base import CompanyHit, DiscoveryQuery
from scout.sources._common import offline, request


def _value(binding, key):
    return (binding.get(key) or {}).get('value', '')


def _hit(b):
    url = _value(b, 'company')
    employees = _value(b, 'employees')
    try:
        count = int(float(employees))
        band = '1-9' if 1 <= count < 10 else '10-49' if count < 50 and count > 0 else '50-249' if count < 250 and count > 0 else '250-999' if count < 1000 and count > 0 else '1000+' if count >= 1000 else None
    except ValueError:
        band = None
    founded = _value(b, 'inception')[:10] or None
    industry = _value(b, 'industryLabel')
    parts = ([f'Industry: {industry}'] if industry else []) + ([f'{employees} employees'] if employees else []) + ([f'Founded {founded}'] if founded else [])
    return CompanyHit(name=_value(b, 'companyLabel'), source='wikidata', url=url, registry_id='WD:' + url.rsplit('/', 1)[-1], website=_value(b, 'website') or None, country=_value(b, 'countryCode') or None, headcount_band=band, founded=founded, snippet='; '.join(parts))


class WikidataSource:
    name = 'wikidata'

    def available(self):
        return True

    def search(self, query: DiscoveryQuery) -> list[CompanyHit]:
        limit = min(20, max(0, query.limit))
        if not limit:
            return []
        if offline():
            data = json.loads((Path(__file__).resolve().parents[2] / 'tests/fixtures/sources/wikidata.json').read_text(encoding='utf-8'))
            bindings = data['results']['bindings']
            words = query.text.casefold().split()
            hits = [_hit(b) for b in bindings if all(w in _value(b, 'companyLabel').casefold() for w in words)]
            return [h for h in hits if (not query.country or h.country == query.country) and (not query.size_bands or h.headcount_band in query.size_bands)][:limit]
        term = json.dumps(query.text.lower(), ensure_ascii=True)
        country = ''
        if query.country:
            country = '?company wdt:P17 ?country. ?country wdt:P297 ' + json.dumps(query.country.upper()) + '. BIND(' + json.dumps(query.country.upper()) + ' AS ?countryCode)'
        sparql = '''SELECT DISTINCT ?company ?companyLabel ?website ?employees ?inception ?industryLabel ?countryCode WHERE {
  ?company wdt:P31/wdt:P279* wd:Q4830453; rdfs:label ?label.
  FILTER(LANG(?label) IN ("en", "fr") && CONTAINS(LCASE(STR(?label)), %s))
  %s
  OPTIONAL { ?company wdt:P856 ?website. }
  OPTIONAL { ?company wdt:P1128 ?employees. }
  OPTIONAL { ?company wdt:P571 ?inception. }
  OPTIONAL { ?company wdt:P452 ?industry. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en,fr". }
} LIMIT %d''' % (term, country, limit)
        data = request(self.name, 'GET', 'https://query.wikidata.org/sparql', params={'query': sparql, 'format': 'json'}, headers={'User-Agent': 'ScoutHackathon/0.1 (educational)'})
        hits = [_hit(b) for b in data.get('results', {}).get('bindings', [])]
        return [h for h in hits if not query.size_bands or h.headcount_band in query.size_bands]
