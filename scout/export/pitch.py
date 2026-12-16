"""Pitch deck export (owner: Daniel, D2). STUB with the agreed interface; Daniel replaces the bodies."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scout.schemas import Brief, ProductProfile


def brief_to_slides(brief: "Brief", profile: "ProductProfile") -> list[dict]:
    """5 slides: title, their situation, pain + trigger, how the product helps, next step + questions.
    Each dict: {title, bullets: [str], sources: [source_id]}. Pure function, no AI call."""
    raise NotImplementedError("D2: Daniel implements this")


def render_deck_html(briefs: list["Brief"], profile: "ProductProfile") -> str:
    """One self-contained HTML deck, one section per slide, arrow-key navigation."""
    raise NotImplementedError("D2: Daniel implements this")
