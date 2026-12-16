from pathlib import Path
from scout.context import RunContext
from scout.schemas import ProductProfile
from scout.tools.reader import read

def analyze(product_text: str, url: str | None, ctx: RunContext) -> ProductProfile:
    page = read(url, ctx.trace, ctx.guard, ctx.cache) if url else None
    return ctx.router.call_json('fast', Path('scout/prompts/analyst.md').read_text(encoding='utf-8'), product_text + '\nWebsite: ' + (page or 'unknown'), ProductProfile, ctx.trace, task='analyst')
