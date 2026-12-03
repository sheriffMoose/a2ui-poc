"""SQLite storage: one JSON blob per case and per section, plus an append-only audit log (no ORM)."""

import json
import sqlite3
from datetime import UTC, datetime

from app.sar.seed import SEED_PATH

DEMO_USER = "demo.investigator"
SECTION_KEYS = ["who", "what", "when", "where", "why", "how", "summary"]

# Reject reason codes (the order is the dropdown order) -> labels.
REJECT_REASONS = {
    "unsupported": "Unsupported by evidence",
    "incorrect": "Factually incorrect",
    "missing": "Missing information",
    "tone": "Wrong tone or wording",
    "other": "Other",
}
AUDIT_FIELDS = [
    "ts", "user", "case_id", "section", "action", "before", "after", "diff", "note", "model",
    "prompt_version",
]  # fmt: skip


def init_db(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS cases (case_id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS sections (case_id TEXT, key TEXT, ord INTEGER, data TEXT,"
        " PRIMARY KEY (case_id, key))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        + ", ".join(AUDIT_FIELDS)
        + ")"
    )
    if conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0] == 0:
        seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
        conn.executemany(
            "INSERT INTO cases VALUES (?, ?)",
            [(c["case_id"], json.dumps(c)) for c in seed["cases"]],
        )
    conn.commit()
    return conn


def get_case(conn: sqlite3.Connection, case_id: str) -> dict:
    row = conn.execute("SELECT data FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    if row is None:
        raise KeyError(case_id)
    return json.loads(row[0])


def get_sections(conn: sqlite3.Connection, case_id: str) -> list[dict]:
    rows = conn.execute("SELECT data FROM sections WHERE case_id = ? ORDER BY ord", (case_id,))
    from app.sar.ui import normalise_section  # ui imports store: imported late

    return [normalise_section(json.loads(data)) for (data,) in rows]  # old rows lack new fields


def save_section(conn: sqlite3.Connection, case_id: str, section: dict) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO sections VALUES (?, ?, ?, ?)",
        (case_id, section["key"], SECTION_KEYS.index(section["key"]), json.dumps(section)),
    )
    conn.commit()


def log_action(
    conn: sqlite3.Connection,
    *,
    case_id: str,
    section: str | None,
    action: str,
    before=None,
    after=None,
    diff=None,
    note=None,
    model=None,
    prompt_version=None,
    user=DEMO_USER,
) -> dict:
    ts = datetime.now(UTC).isoformat(timespec="seconds")
    row = dict(zip(AUDIT_FIELDS, [ts, user, case_id, section, action, before, after, diff, note,
                                  model, prompt_version]))  # fmt: skip
    conn.execute(
        f"INSERT INTO audit ({', '.join(AUDIT_FIELDS)}) VALUES ({', '.join('?' * len(row))})",
        list(row.values()),
    )
    conn.commit()
    return row


def audit_rows(conn: sqlite3.Connection, case_id: str) -> list[dict]:
    rows = conn.execute(
        f"SELECT {', '.join(AUDIT_FIELDS)} FROM audit WHERE case_id = ? ORDER BY id", (case_id,)
    )
    return [dict(zip(AUDIT_FIELDS, r)) for r in rows]
