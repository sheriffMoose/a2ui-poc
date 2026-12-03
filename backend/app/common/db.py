"""The AML case database: SQLite, seeded from backend/data/seed/aml/ on first use (no ORM)."""

import json
import os
import sqlite3
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"
SEED = DATA / "seed" / "aml"
NEWS = SEED / "news"
TABLES = {
    "cases": "case_id TEXT PRIMARY KEY, subject_id, title, expected_disposition",
    "customers": "customer_id TEXT PRIMARY KEY, name, dob, nationality, address, occupation,"
    " risk_rating, kyc_refresh_date, expected_monthly_volume REAL",
    "counterparties": "counterparty_id TEXT PRIMARY KEY, case_id, name, type, country",
    "transactions": "txn_id TEXT PRIMARY KEY, case_id, counterparty_id, date, amount REAL,"
    " currency, direction",
    "watchlist": "entry_id TEXT PRIMARY KEY, name, aliases, dob, nationality, list_name",
}
# One per process; tests swap in an in-memory db. Use it only on the event-loop thread (the AML
# services do: their only to_thread calls are llm.write), so concurrent requests never share it
# across threads; DB work moved to a thread would need a lock (the sar race).
conn: sqlite3.Connection | None = None


def connect(path: str | None = None) -> sqlite3.Connection:
    # Seeding is check-then-insert, so two processes seeding a fresh shared file at once could
    # collide. Safe in practice: no agent touches the DB before the first `open`, and the
    # orchestrator reads the case (seeding it) before it fans out to the specialists.
    c = sqlite3.connect(path or os.environ.get("AML_DB", str(DATA / "aml.db")),
                        check_same_thread=False)  # fmt: skip
    c.row_factory = sqlite3.Row
    for table, cols in TABLES.items():
        c.execute(f"CREATE TABLE IF NOT EXISTS {table} ({cols})")
        if c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0:
            rows = json.loads((SEED / f"{table}.json").read_text(encoding="utf-8"))
            keys = list(rows[0])
            c.executemany(
                f"INSERT INTO {table} ({', '.join(keys)}) VALUES ({', '.join('?' * len(keys))})",
                # Lists (watchlist aliases) are stored as JSON text.
                [
                    [json.dumps(r[k]) if isinstance(r[k], list) else r[k] for k in keys]
                    for r in rows
                ],
            )
    c.commit()
    return c


def get() -> sqlite3.Connection:
    global conn
    if conn is None:
        conn = connect()
    return conn


def news() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(NEWS.glob("*.json"))]
