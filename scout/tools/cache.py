import json
import sqlite3
import time
from pathlib import Path
from typing import Any

class Cache:
    def __init__(self, path: str | Path = '.cache/scout.sqlite'):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute('CREATE TABLE IF NOT EXISTS cache (namespace TEXT, key TEXT, value TEXT, expires REAL, PRIMARY KEY(namespace, key))')
        self.db.commit()
    def get(self, namespace: str, key: str) -> Any | None:
        row = self.db.execute('SELECT value, expires FROM cache WHERE namespace=? AND key=?', (namespace, key)).fetchone()
        return json.loads(row[0]) if row and (row[1] is None or row[1] > time.time()) else None
    def set(self, namespace: str, key: str, value: Any, ttl: float | None = 86400) -> None:
        expires = time.time() + ttl if ttl is not None else None
        self.db.execute('INSERT OR REPLACE INTO cache VALUES (?, ?, ?, ?)', (namespace, key, json.dumps(value), expires))
        self.db.commit()

