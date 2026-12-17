"""Canned offline response for timing-signal selection."""
from __future__ import annotations

import json
import re
from typing import Any


def generate_signals(user: str) -> dict[str, Any]:
    """Keep only mock search results that name the target and describe a trigger."""
    candidate_match = re.search(r"## CANDIDATE\s*\n(.*?)(?=\n\n## |\Z)", user, re.S)
    results_match = re.search(r"## SEARCH RESULTS\s*\n(.*?)(?=\n\nReturn indexes|\Z)", user, re.S)
    if not candidate_match or not results_match:
        return {"keep": []}
    try:
        candidate = json.loads(candidate_match.group(1))
        results = json.loads(results_match.group(1))
    except (json.JSONDecodeError, TypeError):
        return {"keep": []}

    name = str(candidate.get("name") or "").casefold()
    trigger_terms = (
        "hiring", "recruit", "recrute", "new site", "opened", "opening",
        "tender", "won", "funding", "expansion", "new office", "nouveau",
        "chantier", "embauche",
    )
    kept = []
    for index, result in enumerate(results):
        text = f"{result.get('title', '')} {result.get('snippet', '')}".casefold()
        if name and name in text and any(term in text for term in trigger_terms):
            kept.append(index)
        if len(kept) == 3:
            break
    return {"keep": kept}
