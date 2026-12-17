"""UK Companies House advanced-search source (organization records only)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from scout.runenv import env
from scout.sources._common import offline, request
from scout.sources.base import CompanyHit, DiscoveryQuery, SourceError


SIC_HINTS = {
    "construction": ["41201", "41202", "41203", "42110", "42990"],
    "contractor": ["41201", "41202", "41203", "42990"],
    "building": ["41201", "41202", "41203"],
    "public works": ["42110", "42990"],
    "dental": ["86230"],
    "clinic": ["86210", "86230", "86900"],
    "healthcare": ["86210", "86230", "86900"],
    "physiotherapy": ["86900"],
    "retail": ["47190", "47710", "47910"],
    "logistics": ["49410", "52103", "52290"],
    "transport": ["49410", "49320", "52290"],
    "warehouse": ["52103", "52102"],
    "manufacturing": ["25990", "28110", "32990"],
    "industrial": ["25990", "28110", "32990"],
    "hospitality": ["55100", "56101", "56302"],
    "hotel": ["55100"],
    "restaurant": ["56101", "56102"],
    "professional services": ["70229", "73110", "69201"],
    "consult": ["70229", "70221"],
    "agency": ["73110", "73120"],
    "software": ["62012", "62020", "62090"],
    "saas": ["62012", "62020"],
    "technology": ["62012", "62020", "62090"],
    "education": ["85590", "85200", "85310"],
    "school": ["85200", "85310", "85590"],
    "public sector": ["84110", "84120", "84130"],
    "local authority": ["84110", "84130"],
    "agriculture": ["01110", "01500", "01610"],
    "farming": ["01110", "01500", "01610"],
    "finance": ["64191", "64999", "66190"],
    "insurance": ["65120", "66220", "65110"],
    "bank": ["64191", "64192"],
}


def sic_codes_for(text: str) -> list[str]:
    """Return UK SIC 2007 codes suggested by a sector or segment description."""
    lowered = text.casefold()
    return list(dict.fromkeys(
        code
        for hint, codes in SIC_HINTS.items()
        if hint in lowered
        for code in codes
    ))


def _hit(item: dict[str, Any]) -> CompanyHit | None:
    number = str(item.get("company_number") or "").strip()
    name = str(item.get("company_name") or "").strip()
    if not number or not name:
        return None
    address = item.get("registered_office_address") or {}
    city = address.get("locality") if isinstance(address, dict) else None
    codes = item.get("sic_codes") or []
    status = str(item.get("company_status") or "").casefold()
    parts = [f"Company status: {status or 'unknown'}"]
    if item.get("date_of_creation"):
        parts.append(f"Incorporated {item['date_of_creation']}")
    if city:
        parts.append(f"Registered office: {city}")
    if codes:
        parts.append("SIC " + ", ".join(str(code) for code in codes))
    return CompanyHit(
        name=name,
        legal_name=name,
        source="registry:gb",
        title=name,
        url=f"https://find-and-update.company-information.service.gov.uk/company/{number}",
        snippet=". ".join(parts) + ".",
        registry_id=f"UK-CH:{number}",
        country="GB",
        city=str(city).strip() if city else None,
        industry_code=", ".join(str(code) for code in codes) or None,
        active=status == "active",
    )


class UKRegistrySource:
    name = "registry:gb"
    endpoint = "https://api.company-information.service.gov.uk/advanced-search/companies"

    def available(self) -> bool:
        return bool(env("COMPANIES_HOUSE_API_KEY")) and not offline()

    def search(self, query: DiscoveryQuery) -> list[CompanyHit]:
        if query.limit <= 0:
            return []
        if not offline() and not self.available():
            return []
        codes = [code for code in query.industry_codes if re.fullmatch(r"\d{5}", str(code))]
        if not codes:
            codes = sic_codes_for(query.text)
        if offline():
            fixture = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "sources" / "registry_uk.json"
            data = json.loads(fixture.read_text(encoding="utf-8"))
            items = [
                item for item in data.get("items", [])
                if str(item.get("company_status", "")).casefold() == "active"
            ]
            if codes:
                items = [item for item in items if set(codes).intersection(item.get("sic_codes", []))]
            else:
                words = query.text.casefold().split()
                items = [
                    item for item in items
                    if all(word in str(item.get("company_name", "")).casefold() for word in words)
                ]
            if query.region:
                items = [
                    item for item in items
                    if query.region.casefold() in str(
                        (item.get("registered_office_address") or {}).get("locality", "")
                    ).casefold()
                ]
            return [hit for item in items[:query.limit] if (hit := _hit(item)) is not None]

        params: dict[str, Any] = {
            "size": min(500, query.limit),
            "start_index": 0,
            "company_status": "active",
        }
        if codes:
            params["sic_codes"] = ",".join(codes)
        elif query.text.strip():
            params["company_name_includes"] = query.text.strip()
        if query.region:
            params["location"] = query.region
        try:
            data = request(
                self.name,
                "GET",
                self.endpoint,
                params=params,
                auth=(env("COMPANIES_HOUSE_API_KEY"), ""),
            )
        except SourceError as exc:
            if str(exc).endswith(": 404"):
                return []
            raise
        items = data.get("items", []) if isinstance(data, dict) else []
        result = []
        for item in items:
            hit = _hit(item)
            if hit is not None and hit.active:
                result.append(hit)
            if len(result) >= query.limit:
                break
        return result
