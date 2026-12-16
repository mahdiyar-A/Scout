"""Synthetic offline demonstration data; these are not verified prospects."""
import json
from typing import Any
from scout.schemas import RUBRIC

NAMES = ['Bati Horizon', 'Chantiers du Nord', 'Groupe Pierreval Construction', 'Constructions Loire', 'Bâtir Provence', 'Travaux Atlantique']

def search_results() -> list[dict[str, str]]:
    return [{'title': name, 'url': f'https://synthetic-{i}.example.com/', 'snippet': f'{name} is a fictional construction contractor coordinating multiple sites in France.'} for i, name in enumerate(NAMES, 1)]

def page_text(url: str) -> str | None:
    for result in search_results():
        if result['url'] == url:
            return result['snippet'] + ' Synthetic example for offline demonstration.'
    return None

def generate(task: str, user: str) -> dict[str, Any]:
    if task == 'analyst':
        return {'name': 'SiteSnap', 'one_liner': 'Drone photo progress reports for construction sites.', 'problem': 'Manual progress reporting across sites.', 'buyer_type': 'b2b', 'target_customers': ['Mid-size contractors'], 'price_signal': 'unknown', 'geography': 'France', 'assumptions': ['Contractors need recurring site reports.'], 'clarifying_questions': ['What is the expected price?']}
    if task == 'strategist':
        return {'segments': [{'id': f's{i}', 'name': name, 'why': 'Multiple projects may create reporting needs.', 'playbook': 'construction', 'buyer_roles': ['Operations Director'], 'buying_signals': ['Multiple active sites'], 'search_queries': [query], 'challenge_questions': ['Is the reporting budget sufficient?']} for i, (name, query) in enumerate([('Regional general contractors', 'entreprise BTP chantiers France'), ('Civil engineering contractors', 'entreprise travaux publics France'), ('Commercial builders', 'constructeur bâtiments professionnels France')], 1)]}
    if task == 'scout_extract':
        data = json.loads(user)
        return {'candidates': [{'id': f'c{i}', 'name': r['title'], 'website': r['url'], 'domain': f'synthetic-{i}.example', 'country': 'France', 'size_hint': 'unknown', 'segment_id': data['segment']['id'], 'evidence': [{'source_id': f'e{i}', 'url': r['url'], 'title': r['title'], 'snippet': r['snippet']}]} for i, r in enumerate(data['results'], 1)]}
    # The agent payload contains consecutive JSON objects; decode them in order.
    decoder = json.JSONDecoder()
    objects: list[Any] = []
    rest = user.lstrip()
    while rest.startswith('{'):
        obj, end = decoder.raw_decode(rest)
        objects.append(obj)
        rest = rest[end:].lstrip()
    candidate = objects[2] if task == 'judge' else objects[1]
    evidence = candidate['evidence'][0]
    if task == 'judge':
        return {'candidate_id': candidate['id'], 'scores': [{'criterion': criterion, 'score': weight * 0.6 if criterion in ('segment_match', 'need_evidence') else 0, 'max': weight, 'evidence_ids': [evidence['source_id']] if criterion in ('segment_match', 'need_evidence') else [], 'reasoning': 'Synthetic example describes site coordination.' if criterion in ('segment_match', 'need_evidence') else 'unknown'} for criterion, weight in RUBRIC.items()], 'total': 30, 'devils_advocate': 'This is a fictional demo company; budget and need are unknown.', 'confidence': 'low', 'is_competitor': False}
    if task == 'writer':
        return {'candidate_id': candidate['id'], 'company': candidate['name'], 'who_they_are': f"{candidate['name']} is a fictional contractor in this offline demonstration [{evidence['source_id']}].", 'why_fit': [{'point': 'Multiple sites may need progress reporting.', 'source_ids': [evidence['source_id']]}], 'pain_and_trigger': 'Reporting needs and timing are unknown.', 'likely_buyer_role': 'Operations Director', 'opening_angle': 'Ask how site progress is reported today.', 'validation_questions': ['How do you document progress across sites?'], 'risks': ['Fictional demonstration; do not contact.'], 'sources': [evidence]}
    raise ValueError(f'Unknown mock task: {task}')
