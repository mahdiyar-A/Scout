from scout.verify import UNTRUSTED_FIELDS_RULE, sanitized_candidate_json
from pathlib import Path
from scout.context import RunContext
from scout.playbooks import render_playbook
import re
from urllib.parse import urlparse
from scout.schemas import Candidate, FitAssessment, ProductProfile, RUBRIC, Segment

_WORD = re.compile(r"[a-zà-ÿ0-9]{4,}", re.I)
_GENERIC = {'company', 'companies', 'entreprise', 'their', 'there', 'this', 'that', 'with', 'from', 'have', 'which',
            'they', 'them', 'were', 'been', 'into', 'more', 'some', 'also', 'about', 'could', 'would', 'should',
            'may', 'might', 'likely', 'suggests', 'evidence', 'public', 'snippet', 'source', 'unknown', 'shows',
            'segment', 'product', 'need', 'needs', 'fit', 'match', 'matches', 'score', 'based'}


def _words(text: str, drop: set[str]) -> set[str]:
    return {w.casefold() for w in _WORD.findall(text or '')} - _GENERIC - drop


def claim_is_supported(reasoning: str, snippets: list[str], company_name: str) -> bool:
    """Cheap entailment proxy: the reasoning must share at least one content word with the cited text,
    not counting the company's own name. An unrelated citation then cannot earn points just by existing."""
    name_words = _words(company_name, set())
    cited = set().union(*(_words(x, name_words) for x in snippets)) if snippets else set()
    return bool(_words(reasoning, name_words) & cited)


def evidence_confidence(candidate: Candidate) -> str:
    """Confidence from observable evidence quality, independent of the model's own opinion."""
    domains = {urlparse(e.url).netloc.removeprefix('www.') for e in candidate.evidence if e.url}
    own_site = any(d and candidate.domain and d.endswith(candidate.domain) for d in domains)
    corroborated = len(domains) >= 2
    official = bool(candidate.registry_id)
    if len(candidate.evidence) >= 3 and corroborated and (own_site or official):
        return 'high'
    if len(candidate.evidence) >= 2 and (corroborated or official):
        return 'medium'
    return 'low'

def assess(profile: ProductProfile, segment: Segment, candidate: Candidate, ctx: RunContext) -> FitAssessment:
    book = ctx.playbooks.get(segment.playbook or '', {})
    payload = f'## PRODUCT PROFILE\n{profile.model_dump_json()}\n\n## SEGMENT\n{segment.model_dump_json()}\n\n## CANDIDATE\n{sanitized_candidate_json(candidate)}\n\n## PLAYBOOK\n{render_playbook(book)}'
    prompt = Path(__file__).resolve().parent.parent / 'prompts' / 'judge.md'
    result = ctx.router.call_json('judge', prompt.read_text(encoding='utf-8') + '\n' + UNTRUSTED_FIELDS_RULE, payload, FitAssessment, ctx.trace, task='judge')
    result.candidate_id = candidate.id
    valid = {e.source_id for e in candidate.evidence}
    seen: set[str] = set()
    for score in result.scores:
        score.max = RUBRIC[score.criterion]
        score.score = min(score.score, score.max)
        if score.criterion in seen:
            score.score = 0
        seen.add(score.criterion)
        if score.score > 0 and (not score.evidence_ids or not set(score.evidence_ids).issubset(valid)):
            result.unsupported_claims.append(f'{score.criterion}: {score.reasoning}')
            score.score = 0
        elif score.score > 0:
            cited = [f'{e.title} {e.snippet}' for e in candidate.evidence if e.source_id in score.evidence_ids]
            if not claim_is_supported(score.reasoning, cited, candidate.name):
                result.unsupported_claims.append(f'{score.criterion} (cited source does not mention this): {score.reasoning}')
                score.score = 0
    for criterion, weight in RUBRIC.items():
        if criterion not in seen:
            from scout.schemas import RubricScore
            result.scores.append(RubricScore(criterion=criterion, score=0, max=weight, reasoning='unknown'))
    result.total = 0 if result.is_competitor else sum(s.score for s in result.scores)
    order = ['low', 'medium', 'high']
    result.confidence = order[min(order.index(result.confidence), order.index(evidence_confidence(candidate)))]
    return result
