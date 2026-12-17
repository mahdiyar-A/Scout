"""Source-aware, self-contained pitch deck rendering."""
from __future__ import annotations

import html
import re
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from scout.verify import is_safe_public_url

if TYPE_CHECKING:
    from scout.schemas import Brief, ProductProfile


def _source_ids(brief: "Brief") -> list[str]:
    known = {item.source_id for item in brief.sources}
    return [item.source_id for item in brief.sources if item.source_id in known]


def _cited(text: str, source_ids: list[str]) -> str:
    valid_ids = list(dict.fromkeys(source_ids))
    cited_ids = [
        source_id for source_id in dict.fromkeys(re.findall(r"\[([A-Za-z0-9_-]+)\]", text))
        if source_id in valid_ids
    ]
    clean_text = re.sub(r"\s*\[[A-Za-z0-9_-]+\]", "", text).strip()
    citations = cited_ids or valid_ids
    return f"{clean_text} [{', '.join(citations)}]" if citations else clean_text


def _html_text(value: str) -> str:
    without_urls = re.sub(r"https?://\S+", "[link omitted]", value, flags=re.I)
    return html.escape(without_urls)


def brief_to_slides(brief: "Brief", profile: "ProductProfile") -> list[dict]:
    """Create five concise slides, retaining source IDs on factual claims."""
    sources = _source_ids(brief)
    fit_points = [
        _cited(point.point, point.source_ids)
        for point in brief.why_fit
    ]
    situation = _cited(brief.who_they_are, sources)
    pain = _cited(brief.pain_and_trigger, sources)
    bullets_by_slide = [
        [f"{profile.name}: {profile.one_liner}", f"Prepared for {brief.company}"],
        [situation],
        [pain],
        [profile.one_liner, *(fit_points[:2])],
        [brief.opening_angle, *brief.validation_questions[:3]],
    ]
    titles = [
        f"Why {brief.company}, why now?",
        "Their situation",
        "Pain and trigger",
        "How the product helps",
        "Next step and questions",
    ]
    slides = []
    for index, (title, bullets) in enumerate(zip(titles, bullets_by_slide)):
        factual = index in (1, 2)
        slide_bullets = [
            _cited(bullet, sources) if factual else bullet
            for bullet in bullets
        ]
        if index == 3:
            slide_bullets = [bullets[0], *fit_points[:2]]
        slides.append({
            "title": title,
            "bullets": slide_bullets,
            "sources": sources if factual or (index == 3 and fit_points) else [],
        })
    return slides


def render_deck_html(briefs: list["Brief"], profile: "ProductProfile") -> str:
    """Render a self-contained, keyboard-navigable HTML deck with printable slides."""
    sections = []
    slide_number = 0
    for brief in briefs:
        source_by_id = {item.source_id: item for item in brief.sources}
        for slide in brief_to_slides(brief, profile):
            slide_number += 1
            bullets = "".join(f"<li>{_html_text(item)}</li>" for item in slide["bullets"])
            links = []
            for source_id in slide["sources"]:
                evidence = source_by_id.get(source_id)
                if evidence and is_safe_public_url(evidence.url) and urlparse(evidence.url).scheme in ("http", "https"):
                    url = html.escape(evidence.url, quote=True)
                    label = _html_text(f"{source_id}: {evidence.title}")
                    links.append(f'<a href="{url}" target="_blank" rel="noopener noreferrer">{label}</a>')
            source_block = (
                '<nav class="sources" aria-label="Sources">' + " · ".join(links) + "</nav>"
                if links else ""
            )
            sections.append(
                f'<section class="slide" data-slide="{slide_number}" aria-label="Slide {slide_number}">'
                f"<p class=\"eyebrow\">{_html_text(profile.name)} · {slide_number}</p>"
                f"<h1>{_html_text(slide['title'])}</h1><ul>{bullets}</ul>{source_block}</section>"
            )
    if not sections:
        sections = ['<section class="slide"><h1>No briefs to present</h1></section>']
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pitch deck</title><style>
*{box-sizing:border-box}body{margin:0;background:#111827;color:#f9fafb;font:18px/1.5 system-ui,sans-serif}
.slide{display:none;min-height:100vh;padding:8vh 10vw;max-width:1200px;margin:auto}
.slide.active{display:flex;flex-direction:column;justify-content:center}h1{font-size:clamp(2rem,6vw,4.5rem);line-height:1.08;max-width:18ch}
li{margin:.8em 0;max-width:68ch}.eyebrow{color:#93c5fd;text-transform:uppercase;letter-spacing:.12em;font-size:.8rem}
.sources{margin-top:2rem;font-size:.85rem}.sources a{color:#93c5fd}.controls{position:fixed;right:1rem;bottom:1rem;color:#cbd5e1;font-size:.8rem}
@media print{body{background:white;color:#111}.slide,.slide.active{display:flex;min-height:100vh;page-break-after:always;padding:15mm}a{color:#111}}
</style></head><body>""" + "".join(sections) + """
<div class="controls" aria-live="polite"></div><script>
(()=>{const slides=[...document.querySelectorAll('.slide')];let current=0;
function show(index){current=Math.max(0,Math.min(index,slides.length-1));slides.forEach((s,i)=>s.classList.toggle('active',i===current));
document.querySelector('.controls').textContent=(current+1)+' / '+slides.length;}
document.addEventListener('keydown',e=>{if(e.key==='ArrowRight'||e.key==='ArrowDown'||e.key===' '){e.preventDefault();show(current+1);}
if(e.key==='ArrowLeft'||e.key==='ArrowUp'){e.preventDefault();show(current-1);}});show(0);})();
</script></body></html>"""
