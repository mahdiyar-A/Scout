from scout.verify import UNTRUSTED_FIELDS_RULE, sanitized_candidate_json
from pathlib import Path
from scout.context import RunContext
from scout.schemas import Brief, Candidate, FitAssessment, ProductProfile

def write_brief(profile: ProductProfile, candidate: Candidate, assessment: FitAssessment, ctx: RunContext) -> Brief:
    payload = f'## PRODUCT PROFILE\n{profile.model_dump_json()}\n\n## CANDIDATE\n{sanitized_candidate_json(candidate)}\n\n## ASSESSMENT\n{assessment.model_dump_json()}'
    prompt = Path(__file__).resolve().parent.parent / 'prompts' / 'writer.md'
    brief = ctx.router.call_json('smart', prompt.read_text(encoding='utf-8') + '\n' + UNTRUSTED_FIELDS_RULE, payload, Brief, ctx.trace, task='writer')
    brief.candidate_id, brief.company, brief.sources = candidate.id, candidate.name, candidate.evidence
    valid = {e.source_id for e in candidate.evidence}
    brief.why_fit = [p for p in brief.why_fit if p.source_ids and set(p.source_ids).issubset(valid)]
    return brief

def render_markdown(brief: Brief) -> str:
    lines = [f'# {brief.company}', '', '## Who they are', brief.who_they_are, '', '## Why they fit']
    lines += [f"- {p.point} [{', '.join(p.source_ids)}]" for p in brief.why_fit]
    lines += ['', '## Pain and trigger', brief.pain_and_trigger, '', '## Likely buyer role', brief.likely_buyer_role, '', '## Opening angle', brief.opening_angle, '', '## Validation questions']
    lines += ['- ' + q for q in brief.validation_questions]
    lines += ['', '## Risks and unknowns'] + ['- ' + r for r in brief.risks]
    lines += ['', '## Sources'] + [f'- [{e.source_id}] [{e.title}]({e.url}): {e.snippet}' for e in brief.sources]
    return '\n'.join(lines) + '\n'
