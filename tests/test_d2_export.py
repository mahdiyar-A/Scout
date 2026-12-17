from __future__ import annotations

import re
from urllib.parse import urlparse

from scout.export.pdf import brief_to_pdf
from scout.export.pitch import brief_to_slides, render_deck_html
from scout.schemas import Brief, Evidence, FitPoint, ProductProfile


def _brief():
    evidence = Evidence(
        source_id="e1", url="https://example.org/news",
        title="Company expansion", snippet="Company opened a site in Lyon.",
    )
    return Brief(
        candidate_id="c1", company="Example & Sons",
        who_they_are="A regional builder [e1].",
        why_fit=[FitPoint(point="The new site may create a reporting need.", source_ids=["e1"])],
        pain_and_trigger="Opened a Lyon site in 2026 [e1].",
        likely_buyer_role="Operations Director",
        opening_angle="Ask how site progress is reported.",
        validation_questions=["How do you report progress?"],
        risks=["Budget unknown."], sources=[evidence],
    )


def test_five_slides_keep_source_ids_on_factual_bullets():
    profile = ProductProfile(
        name="ScoutProduct", one_liner="Progress reporting", problem="Reporting",
        buyer_type="b2b",
    )
    slides = brief_to_slides(_brief(), profile)

    assert len(slides) == 5
    for index in (1, 2, 3):
        factual_bullets = slides[index]["bullets"][1:] if index == 3 else slides[index]["bullets"]
        assert all("[e1]" in bullet for bullet in factual_bullets)
        assert slides[index]["sources"] == ["e1"]


def test_html_is_self_contained_except_for_source_links():
    html = render_deck_html([_brief()], ProductProfile(
        name="Product", one_liner="Helps teams at https://not-a-source.example/", problem="Manual work",
        buyer_type="b2b",
    ))
    urls = re.findall(r"https?://[^\"'\s<>]+", html)
    assert urls and set(urls) == {"https://example.org/news"}
    assert "ArrowRight" in html and "@media print" in html
    assert "<h1>Why Example &amp; Sons, why now?</h1>" in html


def test_pdf_is_one_page_pdf():
    pdf = brief_to_pdf("# Example\n\n## Why it fits\n\n- A sourced claim [e1].")
    assert pdf.startswith(b"%PDF")
    assert b"/Count 1" in pdf
