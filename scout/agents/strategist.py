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
    result = ctx.router.call_json('smart', Path('scout/prompts/strategist.md').read_text(encoding='utf-8'), instruction + profile.model_dump_json() + books, Segments, ctx.trace, task='strategist')
    return result.segments[:n]
