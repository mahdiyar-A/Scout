"""One-page PDF export for founder-edited brief Markdown."""
from __future__ import annotations

import re
import textwrap

from fpdf import FPDF


def _plain_lines(markdown_text: str, width: int) -> list[str]:
    text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", markdown_text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    lines = []
    for raw in text.splitlines():
        line = re.sub(r"^\s{0,3}#{1,6}\s*", "", raw)
        line = re.sub(r"^\s*[-*+]\s+", "- ", line)
        line = re.sub(r"\*\*([^*]+)\*\*|__([^_]+)__", lambda m: m.group(1) or m.group(2), line)
        line = re.sub(r"[*_~]", "", line).strip()
        if not line:
            lines.append("")
            continue
        safe = line.encode("latin-1", errors="replace").decode("latin-1")
        lines.extend(textwrap.wrap(safe, width=width, break_long_words=True) or [""])
    return lines


def brief_to_pdf(markdown_text: str) -> bytes:
    """Render a concise, one-page PDF with no external system dependencies."""
    pdf = FPDF(format="A4")
    pdf.set_margins(13, 12, 13)
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()
    pdf.set_text_color(25, 38, 56)

    lines = _plain_lines(markdown_text, width=105)
    available_height = pdf.h - 24
    font_size = min(9.0, available_height * 2.8346 / max(1, len(lines)) * 0.72)
    font_size = max(5.5, font_size)
    line_height = font_size * 0.55
    pdf.set_font("Helvetica", size=font_size)
    content_width = pdf.w - pdf.l_margin - pdf.r_margin
    for line in lines:
        if pdf.get_y() + line_height > pdf.h - 12:
            raise ValueError("Brief is too long to fit on one PDF page")
        pdf.set_x(pdf.l_margin)
        if line:
            pdf.multi_cell(content_width, line_height, line)
        else:
            pdf.ln(line_height)
    return bytes(pdf.output())
