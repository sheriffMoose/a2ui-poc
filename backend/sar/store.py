"""SQLite storage: one JSON blob per case (no ORM)."""

import json
import sqlite3

from sar.seed import SEED_PATH


def init_db(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS cases (case_id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    if conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0] == 0:
        seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
        conn.executemany(
            "INSERT INTO cases VALUES (?, ?)",
            [(c["case_id"], json.dumps(c)) for c in seed["cases"]],
        )
        conn.commit()
    return conn
