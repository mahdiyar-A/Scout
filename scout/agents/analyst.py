from scout.verify import UNTRUSTED_RULE, fence
from pathlib import Path
from scout.context import RunContext
from scout.schemas import ProductProfile
from scout.tools.reader import read

def analyze(product_text: str, url: str | None, ctx: RunContext) -> ProductProfile:
    page = read(url, ctx.trace, ctx.guard, ctx.cache) if url else None
    prompt = Path(__file__).resolve().parent.parent / 'prompts' / 'analyst.md'
    return ctx.router.call_json('fast', prompt.read_text(encoding='utf-8') + '\n' + UNTRUSTED_RULE, '## PRODUCT DESCRIPTION\n' + product_text + '\n\n## WEBSITE TEXT\n' + (fence(page, 'WEBSITE TEXT') if page else 'unknown'), ProductProfile, ctx.trace, task='analyst')
