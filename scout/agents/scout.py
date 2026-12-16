"""Scout agent: turns chosen segments into a verified, de-duplicated candidate list.

The heavy lifting lives in scout.discovery (registry + web + code sources, entity resolution, verification).
"""
from pydantic import BaseModel

from scout.context import RunContext
from scout.discovery import discover
from scout.schemas import Candidate, ProductProfile, Segment


class Candidates(BaseModel):
    candidates: list[Candidate]


def find_candidates(profile: ProductProfile, segments: list[Segment], ctx: RunContext, founder_url: str | None = None,
                    never_suggest: list[str] | None = None, constraints: dict | None = None) -> list[Candidate]:
    found: list[Candidate] = []
    already: set[str] = set()  # a company appears once, under the first segment that found it
    for segment in segments:
        ctx.log(f'Segment: {segment.name}')
        found += discover(profile, segment, ctx, constraints, founder_url, never_suggest, already)
    return found
