"""SQLite. Holds the profile, past runs and tracked items, and never a list of scholarships to look for."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (id INTEGER PRIMARY KEY CHECK (id = 1), data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, mode TEXT, started TEXT, finished TEXT, status TEXT, stage TEXT,
  profile TEXT, state TEXT, stop_reason TEXT);
CREATE TABLE IF NOT EXISTS leads (
  id INTEGER PRIMARY KEY, run_id INTEGER REFERENCES runs ON DELETE CASCADE, key TEXT, name TEXT, funder TEXT,
  country TEXT, url TEXT, owner TEXT, angle INTEGER, found_on TEXT, stage TEXT DEFAULT 'found',
  error TEXT, claims TEXT, result TEXT);
CREATE INDEX IF NOT EXISTS leads_run ON leads (run_id);
CREATE TABLE IF NOT EXISTS pages (
  id INTEGER PRIMARY KEY, lead_id INTEGER REFERENCES leads ON DELETE CASCADE, url TEXT, fetched TEXT,
  hash TEXT, title TEXT, text TEXT, error TEXT);
CREATE INDEX IF NOT EXISTS pages_lead ON pages (lead_id);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, run_id INTEGER REFERENCES runs ON DELETE CASCADE, at TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS tracked (
  key TEXT PRIMARY KEY, lead_id INTEGER, name TEXT, url TEXT, country TEXT, status TEXT, next_action TEXT,
  date TEXT, projected INTEGER, notes TEXT);
"""
_ready: set[str] = set()


def _connect() -> sqlite3.Connection:
    path = config.DATA / "fullride.db"
    if str(path) not in _ready or not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=30)) as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
        _ready.add(str(path))
    c = sqlite3.connect(path, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def rows(sql: str, *args) -> list[dict]:
    with closing(_connect()) as c:
        return [dict(r) for r in c.execute(sql, args)]


def row(sql: str, *args) -> dict | None:
    return next(iter(rows(sql, *args)), None)


def execute(sql: str, *args) -> int:
    with closing(_connect()) as c, c:
        return c.execute(sql, args).lastrowid


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def loads(text: str | None, default=None):
    return json.loads(text) if text else default
