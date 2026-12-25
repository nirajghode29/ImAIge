from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path


class Store:
    def __init__(self, path: Path):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self.db:
            self.db.execute('CREATE TABLE IF NOT EXISTS assets (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
            self.db.execute('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
            self.db.execute('CREATE TABLE IF NOT EXISTS state (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
        for job in self.all('jobs'):
            if job['status'] not in ('complete', 'error', 'cancelled'):
                job.update(status='error', message='The app restarted. Run this image again.')
                self.put('jobs', job)

    def put(self, table, item):
        assert table in ('assets', 'jobs', 'state')
        with self.lock, self.db:
            self.db.execute(f'INSERT OR REPLACE INTO {table} VALUES (?, ?)',
                            (item['id'], json.dumps(item)))

    def get(self, table, item_id):
        assert table in ('assets', 'jobs', 'state')
        with self.lock:
            row = self.db.execute(f'SELECT data FROM {table} WHERE id=?', (item_id,)).fetchone()
        return json.loads(row['data']) if row else None

    def all(self, table):
        assert table in ('assets', 'jobs', 'state')
        with self.lock:
            rows = self.db.execute(f'SELECT data FROM {table} ORDER BY rowid DESC').fetchall()
        return [json.loads(row['data']) for row in rows]

    def close(self):
        self.db.close()
