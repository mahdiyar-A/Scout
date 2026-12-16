"""Per-run settings that must never leak between app visitors.

Streamlit serves every visitor from one process, so os.environ is shared by all of them. The app sets a
per-session overlay here at the start of each script run; library code reads settings through env().
An overlay value of '' hides the process value (for example: this visitor switched Offline demo off).
"""
from __future__ import annotations

import contextvars
import os
from contextlib import contextmanager

_overlay: contextvars.ContextVar[dict[str, str] | None] = contextvars.ContextVar('scout_env_overlay', default=None)


def env(name: str, default: str | None = None) -> str | None:
    overlay = _overlay.get()
    if overlay is not None and name in overlay:
        return overlay[name] or default
    return os.getenv(name, default)


def offline() -> bool:
    return env('SCOUT_OFFLINE') == '1' or env('SCOUT_PROVIDER_OVERRIDE') == 'mock'


def set_overlay(values: dict[str, str]) -> None:
    """Set for the current thread/context (one Streamlit script run)."""
    _overlay.set(dict(values))


@contextmanager
def overlay(values: dict[str, str]):
    token = _overlay.set(dict(values))
    try:
        yield
    finally:
        _overlay.reset(token)
