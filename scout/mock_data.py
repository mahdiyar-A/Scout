"""Synthetic offline demonstration data; all companies below are fictional."""
import json
import re
from typing import Any
from scout.schemas import RUBRIC

COMPANIES = [
    ('Bati Horizon', 'regional', 'Fictional regional contractor Bati Horizon opened two construction sites near Lyon.'),
    ('Chantiers du Nord', 'regional', 'Fictional contractor Chantiers du Nord is hiring a site quality lead in Lille.'),
    ('DroneVue', 'regional', 'Fictional DroneVue sells drone inspection and photo progress reports for construction sites.'),
    ('Routes Atlantique', 'public', 'Fictional public works firm Routes Atlantique won a road maintenance tender in Nantes.'),
    ('Terra Voirie', 'public', 'Fictional public works firm Terra Voirie started a bridge rehabilitation project in Tours.'),
    ('Immo Rivage', 'developer', 'Fictional property developer Immo Rivage launched a housing development in Bordeaux.'),
    ('Cite Nouvelle', 'developer', 'Fictional property developer Cite Nouvelle announced a mixed-use project in Toulouse.'),
    ('Patrimoine Services', 'facility', 'Fictional facility manager Patrimoine Services added three commercial buildings to its portfolio.'),
    ('Batiment Gestion', 'facility', 'Fictional facility manager Batiment Gestion is hiring a building operations coordinator.'),
]


def search_results(query: str = '') -> list[dict[str, str]]:
    q = query.lower()
    group = next((g for marker, g in [('regional', 'regional'), ('public', 'public'), ('developer', 'developer'), ('facility', 'facility')] if marker in q), None)
    results = [{'title': name, 'url': f"https://{re.sub(r'[^a-z]+', '-', name.lower()).strip('-')}.example/", 'snippet': snippet} for i, (name, category, snippet) in enumerate(COMPANIES, 1) if group is None or category == group]
    if group in (None, 'regional'):
        results.append({'title': 'Construction directory', 'url': 'https://www.pagesjaunes.fr/annuaire/construction', 'snippet': 'Fictional directory listing for construction companies.'})
    return results


def page_text(url: str) -> str | None:
    return next((r['snippet'] + ' Synthetic demo data.' for r in search_results() if r['url'] == url), None)


def section(user: str, name: str) -> Any:
    match = re.search(r'^## ' + re.escape(name) + r'\s*\n(.*?)(?=\n\n## |\Z)', user, re.M | re.S)
    if not match:
        raise ValueError(f'Missing section: {name}')
    return json.loads(match.group(1).strip())


def generate(task: str, user: str) -> dict[str, Any]:
    if task == 'analyst':
        b2c = any(x in user.lower() for x in ('meal kit', 'consumers', 'app for people'))
        return {'name': 'Consumer product' if b2c else 'SiteSnap', 'one_liner': 'A product for consumers.' if b2c else 'Fictional demo: drone photo progress reports for construction sites.', 'problem': 'unknown' if b2c else 'Manual progress reporting across sites.', 'buyer_type': 'b2c' if b2c else 'b2b', 'target_customers': ['Consumers'] if b2c else ['Mid-size contractors'], 'price_signal': 'unknown', 'geography': 'France', 'assumptions': ['Contractors need recurring site reports.', 'Drone coverage is permitted at each site.', 'Contractors will pay 900 EUR per month per site.'], 'clarifying_questions': ['What is the expected price?', 'Which sites can be flown legally?']}
    if task == 'strategist':
        profile = section(user, 'PRODUCT PROFILE')
        b2c = profile['buyer_type'] in ('b2c', 'unclear')
        specs = [('regional', 'Regional general contractors', 'operations director'), ('public', 'Public-works firms', 'project director'), ('developer', 'Property developers', 'development director'), ('facility', 'Facility managers', 'facilities director')]
        if b2c:
            specs = [('regional', 'Specialist retailers', 'category manager'), ('public', 'Community partners', 'partnerships lead'), ('developer', 'Distribution partners', 'commercial director'), ('facility', 'Consumer communities', 'community manager')]
        return {'segments': [{'id': f's{i}', 'name': name, 'why': ('Channel partner or community that could reach consumers; validate distribution fit.' if b2c else 'Fictional demo segment with projects that may need progress reporting.'), 'playbook': 'construction', 'buyer_roles': [role], 'buying_signals': ['New projects', 'Hiring operations staff'], 'red_flags': ['No relevant projects', 'Competing drone reporting service'], 'search_queries': [f'{group} entreprise chantiers France projets', f'{group} société travaux nouveaux projets France', f'{group} company construction projects France', f'{group} company project news France'], 'challenge_questions': ['Can this company size support 900 EUR per site per month?', 'Is aerial reporting useful enough to replace current workflows?']} for i, (group, name, role) in enumerate(specs, 1)]}
    if task == 'discovery_extract':
        block = re.search(r'<<<UNTRUSTED SEARCH RESULTS[^\n]*\n(.*?)\nEND UNTRUSTED SEARCH RESULTS>>>', user, re.S)
        results = json.loads(block.group(1)) if block else []
        return {'companies': [{'name': r['title'], 'website': r['url'], 'evidence_urls': [r['url']]} for r in results]}
    if task == 'scout_extract':
        segment = section(user, 'SEGMENT')
        results = section(user, 'SEARCH RESULTS')
        return {'candidates': [{'id': f'c{i}', 'name': r['title'], 'website': r['url'], 'domain': '', 'country': 'France', 'size_hint': 'unknown', 'segment_id': segment['id'], 'evidence': [{'source_id': f'e{i}', 'url': r['url'], 'title': r['title'], 'snippet': r['snippet']}]} for i, r in enumerate(results, 1)]}
    candidate = section(user, 'CANDIDATE')
    evidence = candidate['evidence'][0]
    if task == 'judge':
        index = next((i for i, (name, _, _) in enumerate(COMPANIES) if name == candidate['name']), 0)
        fractions = [0.88, 0.73, 0.55, 0.78, 0.62, 0.68, 0.49, 0.58, 0.35]
        fraction = fractions[index]
        scores = [{'criterion': criterion, 'score': round(weight * fraction, 1), 'max': weight, 'evidence_ids': [evidence['source_id']], 'reasoning': 'Fictional public snippet suggests relevance; actual need and budget are unknown.'} for criterion, weight in RUBRIC.items()]
        return {'candidate_id': candidate['id'], 'scores': scores, 'total': round(sum(s['score'] for s in scores), 1), 'devils_advocate': ['The new sites may already have a reporting system.', 'Hiring does not establish a drone reporting budget.', 'This company sells a similar drone service.', 'A tender win may not require aerial reporting.', 'Bridge works may prohibit drone flights.', 'A developer may outsource site reporting.', 'Project timing and budget are unconfirmed.', 'Facilities may not have active construction.', 'A hiring signal does not prove demand.'][index], 'confidence': ['high', 'medium', 'low'][index % 3], 'is_competitor': candidate['name'] == 'DroneVue'}
    if task == 'writer':
        source = evidence['source_id']
        return {'candidate_id': candidate['id'], 'company': candidate['name'], 'who_they_are': f"{candidate['name']} is a fictional demo company [{source}].", 'why_fit': [{'point': p, 'source_ids': [source]} for p in ['Its stated activity may involve site coordination.', 'Its reported project could create a progress reporting need.', 'The public snippet offers a starting point for validation.']], 'pain_and_trigger': f"Potential trigger: {evidence['snippet']} The actual pain is unknown.", 'likely_buyer_role': 'Operations Director', 'opening_angle': 'Ask how the team tracks progress and shares updates across its projects.', 'validation_questions': ['How do you document progress today?', 'Who owns the reporting budget?', 'Would drone access be permitted at your sites?'], 'risks': ['Synthetic demo data - do not contact', 'Budget and actual need are unknown.'], 'sources': candidate['evidence']}
    raise ValueError(f'Unknown mock task: {task}')
