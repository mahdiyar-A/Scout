from __future__ import annotations

from scout.sources.base import DiscoveryQuery
from scout.sources.registry_uk import UKRegistrySource, sic_codes_for


def test_offline_fixture_maps_company_fields_without_personal_data(monkeypatch):
    monkeypatch.setenv("SCOUT_OFFLINE", "1")
    hits = UKRegistrySource().search(DiscoveryQuery(
        text="general contractor", country="GB", industry_codes=["41202"], limit=10,
    ))

    assert [hit.name for hit in hits] == ["Northstar Works Ltd"]
    assert hits[0].registry_id == "UK-CH:SC123456"
    assert hits[0].city == "Glasgow"
    assert hits[0].active is True
    assert hits[0].industry_code == "41202"
    assert all(not hasattr(hit, "officers") for hit in hits)


def test_status_filter_and_sic_mapping(monkeypatch):
    monkeypatch.setenv("SCOUT_OFFLINE", "1")
    hits = UKRegistrySource().search(DiscoveryQuery(
        text="construction", country="GB", limit=10,
    ))

    assert all(hit.active for hit in hits)
    assert "41202" in sic_codes_for("construction contractors")
    assert "86230" in sic_codes_for("dental clinics")


def test_availability_requires_key_and_online_mode(monkeypatch):
    source = UKRegistrySource()
    monkeypatch.delenv("COMPANIES_HOUSE_API_KEY", raising=False)
    monkeypatch.delenv("SCOUT_OFFLINE", raising=False)
    monkeypatch.delenv("SCOUT_PROVIDER_OVERRIDE", raising=False)
    assert not source.available()
    monkeypatch.setenv("COMPANIES_HOUSE_API_KEY", "test-key")
    assert source.available()
    monkeypatch.setenv("SCOUT_OFFLINE", "1")
    assert not source.available()


def test_live_query_uses_auth_and_sic_codes(monkeypatch):
    monkeypatch.delenv("SCOUT_OFFLINE", raising=False)
    monkeypatch.delenv("SCOUT_PROVIDER_OVERRIDE", raising=False)
    monkeypatch.setenv("COMPANIES_HOUSE_API_KEY", "test-key")
    seen = {}

    def fake_request(name, method, url, **kwargs):
        seen.update(name=name, method=method, url=url, **kwargs)
        return {"items": [{
            "company_name": "Northstar Works Ltd",
            "company_number": "SC123456",
            "company_status": "active",
            "registered_office_address": {"locality": "Glasgow"},
            "sic_codes": ["41202"],
        }]}

    monkeypatch.setattr("scout.sources.registry_uk.request", fake_request)
    hits = UKRegistrySource().search(DiscoveryQuery(
        text="general contractor", country="GB", industry_codes=["41202"], limit=4,
    ))

    assert len(hits) == 1
    assert seen["auth"] == ("test-key", "")
    assert seen["params"]["sic_codes"] == "41202"
    assert seen["params"]["company_status"] == "active"
