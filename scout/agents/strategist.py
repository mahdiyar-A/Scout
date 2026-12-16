from pathlib import Path
from pydantic import BaseModel
from scout.context import RunContext
from scout.playbooks import match_playbooks, render_playbook
from scout.schemas import ProductProfile, Segment

class Segments(BaseModel):
    segments: list[Segment]

def propose_segments(profile: ProductProfile, ctx: RunContext, n: int = 3) -> list[Segment]:
    if not 3 <= n <= 5:
        raise ValueError('n must be between 3 and 5')
    books = '\n'.join(render_playbook(p) for p in match_playbooks(profile.model_dump_json(), ctx.playbooks))
    instruction = f'Propose {n} segments. For B2C, explicitly identify channel partners or communities.'
    prompt = Path(__file__).resolve().parent.parent / 'prompts' / 'strategist.md'
    payload = f'## INSTRUCTIONS\n{instruction}\n\n## PRODUCT PROFILE\n{profile.model_dump_json()}\n\n## PLAYBOOK\n{books or "unknown"}'
    result = ctx.router.call_json('smart', prompt.read_text(encoding='utf-8'), payload, Segments, ctx.trace, task='strategist')
    return result.segments[:n]
