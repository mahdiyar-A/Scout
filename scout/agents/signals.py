"""Signals agent (owner: Daniel, D1). Finds timing triggers for a candidate company.

STUB: keeps the agreed interface so the pipeline runs. Daniel replaces the body.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scout.context import RunContext
    from scout.schemas import Candidate, Evidence, ProductProfile, Segment


def find_signals(profile: "ProductProfile", segment: "Segment", candidate: "Candidate", ctx: "RunContext") -> list["Evidence"]:
    """Return 0-3 new Evidence items about timing triggers for this company. Never raise for 'nothing found'."""
    return []
