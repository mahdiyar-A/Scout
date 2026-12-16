from scout.verify import UNTRUSTED_FIELDS_RULE, sanitized_candidate_json
from pathlib import Path
from scout.context import RunContext
from scout.playbooks import render_playbook
from scout.schemas import Candidate, FitAssessment, ProductProfile, RUBRIC, Segment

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
    for criterion, weight in RUBRIC.items():
        if criterion not in seen:
            from scout.schemas import RubricScore
            result.scores.append(RubricScore(criterion=criterion, score=0, max=weight, reasoning='unknown'))
    result.total = 0 if result.is_competitor else sum(s.score for s in result.scores)
    if len(candidate.evidence) < 2:
        result.confidence = 'low'
    return result
