from dataclasses import asdict
import httpx
import pytest
from scout.sources.base import CompanyHit, DiscoveryQuery, SourceError
from scout.sources.registry_fr import FrenchRegistrySource, BAND_TO_TRANCHES, TRANCHE_TO_BAND, naf_codes_for
from scout.sources.registry_uk import UKRegistrySource
from scout.sources.wikidata import WikidataSource
from scout.sources.github_orgs import GitHubOrgSource
from scout.sources.registry import build_sources
from scout.sources.web import ExaSource, WebSearchCascade, clean_title, is_directory

@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv('SCOUT_OFFLINE', '1')

def test_french_fixture():
    hits = FrenchRegistrySource().search(DiscoveryQuery(text='Exemple', limit=20))
    assert len(hits) == 8
    assert hits[0].name == 'Exemple Bâtiment Lyon'
    assert hits[0].headcount_band == '50-249'
    assert hits[0].registry_id == 'FR-SIREN:111111111'
    assert next(h for h in hits if h.registry_id.endswith('666666666')).active is False
    assert next(h for h in hits if h.registry_id.endswith('777777777')).opted_out
    assert all('dirigeants' not in asdict(hit) and 'PersonneFictive' not in str(asdict(hit)) for hit in hits)
    assert FrenchRegistrySource().search(DiscoveryQuery(text='Exemple', size_bands=['50-249'], limit=20))[0].headcount_band == '50-249'
    assert '41.20B' in naf_codes_for('entreprise de construction')

def test_band_mapping():
    for band, codes in BAND_TO_TRANCHES.items():
        assert all(TRANCHE_TO_BAND[code] == band for code in codes)

def test_wikidata_fixture():
    hits = WikidataSource().search(DiscoveryQuery(text='software', country='FR'))
    assert len(hits) == 1
    assert hits[0].registry_id == 'WD:Q123456789'
    assert hits[0].website == 'https://example.com'
    assert hits[0].headcount_band == '50-249'

def test_web_helpers():
    assert is_directory('https://fr.wikipedia.org/wiki/Example')
    assert is_directory('https://www.pappers.fr/entreprise/example')
    assert not is_directory('https://pappers.fr.example.com/')
    assert clean_title('Example SARL | Annuaire') == 'Example SARL'
    assert clean_title('Example SARL - Accueil') == 'Example SARL'

def test_cascade_fallback_and_deduplication():
    class Fake:
        def __init__(self, name, hits=None):
            self.name, self.hits = name, hits
        def available(self):
            return True
        def search(self, query):
            if self.hits is None:
                raise SourceError('fake: 503')
            return self.hits
    first = CompanyHit(name='A', source='second', url='https://a.example')
    second = CompanyHit(name='B', source='third', url='https://b.example')
    cascade = WebSearchCascade([Fake('broken'), Fake('second', [first]), Fake('third', [first, second])])
    assert cascade.search(DiscoveryQuery(text='test', limit=2)) == [first, second]
    assert cascade.answering_sources == ['second', 'third']

def test_source_selection():
    sources = build_sources('FR', 'software')
    assert isinstance(sources['registry'][0], FrenchRegistrySource)
    assert isinstance(sources['code'][0], GitHubOrgSource)
    assert not build_sources('US', 'restaurant')['code']
    assert not any(isinstance(s, FrenchRegistrySource) for s in build_sources('US', '')['registry'])
    assert isinstance(build_sources('GB', '')['registry'][0], UKRegistrySource)

def test_error_does_not_expose_key(monkeypatch):
    monkeypatch.delenv('SCOUT_OFFLINE')
    monkeypatch.delenv('SCOUT_PROVIDER_OVERRIDE', raising=False)
    monkeypatch.setenv('EXA_API_KEY', 'secret-test-key')
    transport = httpx.MockTransport(lambda req: httpx.Response(401, request=req, text='secret-test-key'))
    def fake_request(method, url, **kwargs):
        with httpx.Client(transport=transport) as client:
            return client.request(method, url, **kwargs)
    monkeypatch.setattr(httpx, 'request', fake_request)
    with pytest.raises(SourceError) as exc:
        ExaSource().search(DiscoveryQuery(text='test'))
    assert str(exc.value) == 'web:exa: 401'
    assert 'secret-test-key' not in str(exc.value)
