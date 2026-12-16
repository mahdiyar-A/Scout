from __future__ import annotations

from scout.runenv import env, offline as _offline
import os
import re
import threading
import time
import httpx
from scout.sources.base import SourceError

_lock = threading.Lock()
_last_calls: dict[str, float] = {}


def offline() -> bool:
    return _offline()


def rate_limit(name: str, interval: float = 0.2) -> None:
    with _lock:
        delay = interval - (time.monotonic() - _last_calls.get(name, 0.0))
        if delay > 0:
            time.sleep(delay)
        _last_calls[name] = time.monotonic()


def request(name: str, method: str, url: str, **kwargs):
    rate_limit(name)
    try:
        response = httpx.request(method, url, timeout=15, **kwargs)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as exc:
        status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else 0
        raise SourceError(f'{name}: {status}') from None
    except (ValueError, TypeError):
        raise SourceError(f'{name}: 0') from None


def clean_text(value) -> str:
    text = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '', str(value or ''))
    return re.sub(r'(?<!\w)\+?\d[\d ()/.\-]{7,}\d(?!\w)', '', text).strip()
