from __future__ import annotations

import json
from pathlib import Path
from scout.sources.base import CompanyHit, DiscoveryQuery
from scout.sources._common import offline, request

BAND_TO_TRANCHES = {'1-9': ['01', '02', '03'], '10-49': ['11', '12'], '50-249': ['21', '22'], '250-999': ['31', '32'], '1000+': ['41', '42', '51', '52', '53']}
TRANCHE_TO_BAND = {code: band for band, codes in BAND_TO_TRANCHES.items() for code in codes}
NAF_HINTS = {
    # construction and real estate
    'general contractor': ['41.20A', '41.20B'], 'contractor': ['41.20A', '41.20B'], 'construction': ['41.20A', '41.20B'], 'bâtiment': ['41.20A', '41.20B'], 'btp': ['41.20B', '42.11Z'],
    'public works': ['42.11Z', '42.99Z'], 'public-works': ['42.11Z', '42.99Z'], 'travaux publics': ['42.11Z', '42.99Z'], 'civil engineering': ['42.99Z', '71.12B'],
    'property developer': ['41.10A', '41.10B', '41.10C'], 'promoteur': ['41.10A', '41.10B'], 'real estate': ['68.31Z', '68.20B'], 'immobilier': ['68.31Z', '68.20B'],
    'facility manag': ['81.10Z', '68.32A'], 'property manag': ['68.32A'], 'cleaning': ['81.21Z'], 'nettoyage': ['81.21Z'], 'architect': ['71.11Z'], 'architecte': ['71.11Z'],
    # health
    'dentist': ['86.23Z'], 'dental': ['86.23Z'], 'dentiste': ['86.23Z'], 'physiotherap': ['86.90E'], 'kinésithérapeute': ['86.90E'], 'clinic': ['86.10Z', '86.22C'], 'clinique': ['86.10Z'],
    'medical practice': ['86.21Z', '86.22C'], 'pharmacy': ['47.73Z'], 'pharmacie': ['47.73Z'], 'nursing home': ['87.10A'], 'ehpad': ['87.10A'], 'laborator': ['86.90B'],
    # hospitality and retail
    'restaurant': ['56.10A'], 'café': ['56.30Z'], 'bar ': ['56.30Z'], 'hotel': ['55.10Z'], 'hôtel': ['55.10Z'], 'bakery': ['10.71C', '47.24Z'], 'boulangerie': ['10.71C'],
    'retail': ['47.19B', '47.71Z'], 'commerce de détail': ['47.19B'], 'e-commerce': ['47.91A', '47.91B'], 'ecommerce': ['47.91A', '47.91B'], 'supermarket': ['47.11D'], 'florist': ['47.76Z'],
    # logistics and industry
    'logistics': ['52.10B', '52.29A'], 'logistique': ['52.10B', '52.29A'], 'warehouse': ['52.10B'], 'entrepôt': ['52.10B'], 'trucking': ['49.41A'], 'transport': ['49.41A', '49.41B'],
    'manufactur': ['25.62B', '28.99B'], 'industrie': ['25.11Z', '25.62B'], 'factory': ['25.62B'], 'usine': ['25.62B'], 'food processing': ['10.89Z'], 'agroalimentaire': ['10.89Z'],
    'farm': ['01.11Z', '01.50Z'], 'agricult': ['01.11Z', '01.50Z'], 'winery': ['11.02B'], 'vineyard': ['01.21Z'], 'viticult': ['01.21Z'],
    # services and software
    'software': ['62.01Z', '58.29C'], 'saas': ['58.29C', '62.01Z'], 'logiciel': ['62.01Z', '58.29C'], 'it services': ['62.02A'], 'esn': ['62.02A'], 'agency': ['73.11Z'], 'marketing': ['73.11Z'],
    'consulting': ['70.22Z'], 'conseil': ['70.22Z'], 'accounting': ['69.20Z'], 'accountant': ['69.20Z'], 'comptab': ['69.20Z'], 'law firm': ['69.10Z'], 'lawyer': ['69.10Z'], 'avocat': ['69.10Z'],
    'recruit': ['78.10Z'], 'staffing': ['78.20Z'], 'school': ['85.31Z', '85.59A'], 'école': ['85.31Z'], 'training': ['85.59A'], 'formation': ['85.59A'],
    'insurance': ['65.12Z', '66.22Z'], 'assurance': ['65.12Z', '66.22Z'], 'bank': ['64.19Z'], 'banque': ['64.19Z'], 'gym': ['93.13Z'], 'fitness': ['93.13Z'], 'hair salon': ['96.02A'], 'coiffure': ['96.02A'],
    'security': ['80.10Z'], 'sécurité': ['80.10Z'], 'car dealer': ['45.11Z'], 'garage': ['45.20A'], 'auto repair': ['45.20A'],
}


GENERIC_HINTS = {'clinic', 'clinique'}  # 'dental clinic' must not pull in hospitals (86.10Z)


def naf_codes_for(text: str) -> list[str]:
    text = text.casefold()
    specific = [code for word, codes in NAF_HINTS.items() if word in text and word not in GENERIC_HINTS for code in codes]
    if specific:
        return list(dict.fromkeys(specific))
    return list(dict.fromkeys(code for word, codes in NAF_HINTS.items() if word in text for code in codes))


def _name(value):
    return str(value or '').title()


def _hit(item):
    siren = str(item.get('siren') or '')
    city = (item.get('siege') or {}).get('libelle_commune')
    city = _name(city) if city else None
    code = item.get('activite_principale')
    tranche = item.get('tranche_effectif_salarie')
    active = item.get('etat_administratif') == 'A'
    full = str(item.get('nom_complet') or '')
    base, _, trade = full.partition('(')
    trade = trade.rstrip(') ').strip()
    parts = [f'Trade names: {_name(trade)}'] if trade and _name(trade) != _name(base.strip()) else []
    if item.get('date_creation'):
        parts.append('Registered ' + str(item['date_creation']) + (f' in {city}' if city else ''))
    elif city:
        parts.append('Registered in ' + city)
    if code:
        parts.append('NAF ' + str(code))
    if tranche in TRANCHE_TO_BAND:
        parts.append(TRANCHE_TO_BAND[tranche] + ' employees' + (f" ({item['annee_tranche_effectif_salarie']})" if item.get('annee_tranche_effectif_salarie') else ''))
    parts.append('active' if active else 'closed')
    opposition = item.get('opposition_diffusion_commerciale', False)
    opted_out = opposition is True or str(opposition).lower() in ('true', '1', 'oui')
    if item.get('statut_diffusion') is not None and item.get('statut_diffusion') != 'O':
        opted_out = True
    return CompanyHit(name=_name(base.strip() or full), legal_name=item.get('nom_raison_sociale'), source='registry:fr', registry_id='FR-SIREN:' + siren, country='FR', city=city, headcount_band=TRANCHE_TO_BAND.get(tranche), founded=item.get('date_creation'), industry_code=code, active=active, opted_out=opted_out, url='https://annuaire-entreprises.data.gouv.fr/entreprise/' + siren, snippet=', '.join(parts) + '.')


class FrenchRegistrySource:
    name = 'registry:fr'

    def available(self):
        return True

    def search(self, query: DiscoveryQuery) -> list[CompanyHit]:
        if query.limit <= 0:
            return []
        codes = query.industry_codes
        tranches = [code for band in query.size_bands for code in BAND_TO_TRANCHES.get(band, [])]
        if offline():
            data = json.loads((Path(__file__).resolve().parents[2] / 'tests/fixtures/sources/registry_fr.json').read_text(encoding='utf-8'))
            items = data.get('results', [])
            words = query.text.casefold().split()
            items = [x for x in items if all(w in str(x.get('nom_complet', '')).casefold() for w in words)]
            if codes:
                items = [x for x in items if x.get('activite_principale') in codes]
            if tranches:
                items = [x for x in items if x.get('tranche_effectif_salarie') in tranches]
            if query.region:
                items = [x for x in items if query.region in ((x.get('siege') or {}).get('region'), (x.get('siege') or {}).get('departement'))]
            return [_hit(x) for x in items[:query.limit]]
        if not codes:
            return []  # free-text on English segment names only matches company names: noise, not prospects
        params = {'etat_administratif': 'A', 'per_page': min(25, query.limit), 'page': 1, 'activite_principale': ','.join(codes)}
        if tranches:
            params['tranche_effectif_salarie'] = ','.join(tranches)
        if query.region:
            params['departement' if len(query.region) in (2, 3) else 'region'] = query.region
        hits = []
        while len(hits) < query.limit:
            data = request(self.name, 'GET', 'https://recherche-entreprises.api.gouv.fr/search', params=params)
            items = data.get('results', [])
            # Sole traders (legal form 1xxx) are registered under a private person's name: never prospect them
            hits.extend(_hit(x) for x in items if not str(x.get('nature_juridique') or '').startswith('1'))
            if not items or params['page'] >= data.get('total_pages', 1):
                break
            params['page'] += 1
        return hits[:query.limit]
