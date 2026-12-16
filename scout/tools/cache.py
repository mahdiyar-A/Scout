import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class Cache:
    """Small SQLite cache. Streamlit runs each rerun in a new thread, so the connection is shared behind a lock."""

    def __init__(self, path: str | Path = '.cache/scout.sqlite'):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=10)
        with self._lock:
            self.db.execute('CREATE TABLE IF NOT EXISTS cache (namespace TEXT, key TEXT, value TEXT, expires REAL, PRIMARY KEY(namespace, key))')
            self.db.commit()

    def get(self, namespace: str, key: str) -> Any | None:
        with self._lock:
            row = self.db.execute('SELECT value, expires FROM cache WHERE namespace=? AND key=?', (namespace, key)).fetchone()
        return json.loads(row[0]) if row and (row[1] is None or row[1] > time.time()) else None

    def set(self, namespace: str, key: str, value: Any, ttl: float | None = 86400) -> None:
        expires = time.time() + ttl if ttl is not None else None
        with self._lock:
            self.db.execute('INSERT OR REPLACE INTO cache VALUES (?, ?, ?, ?)', (namespace, key, json.dumps(value), expires))
            self.db.commit()
