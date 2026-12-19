import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "cashcompass.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS txns (
  id INTEGER PRIMARY KEY,
  date TEXT NOT NULL, amount REAL NOT NULL, direction TEXT NOT NULL,
  account TEXT NOT NULL, card_last4 TEXT, payee TEXT NOT NULL, vpa TEXT, ref TEXT,
  balance REAL, avail_limit REAL, category TEXT NOT NULL, needs_review INTEGER DEFAULT 0,
  suggestion TEXT, source TEXT NOT NULL, raw TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS txn_ref ON txns(ref) WHERE ref IS NOT NULL;
CREATE TABLE IF NOT EXISTS labels (payee TEXT PRIMARY KEY, category TEXT NOT NULL);
"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con
