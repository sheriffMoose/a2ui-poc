"""Append-only audit of every action and rejected UI (written only by the orchestrator)."""

import json
import sqlite3
from datetime import UTC, datetime

DEMO_USER = "demo.investigator"
MAX_PAYLOAD = 10_240  # bytes of JSON kept per row; a rogue agent must not bloat the audit table
FIELDS = ["ts", "user", "case_id", "owning_agent", "action", "payload", "reason"]


def _table(conn: sqlite3.Connection) -> sqlite3.Connection:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        + ", ".join(FIELDS)
        + ")"
    )
    return conn


def capped(payload) -> str:
    text = json.dumps(payload)
    if len(text) <= MAX_PAYLOAD:
        return text
    return json.dumps({"truncated": True, "preview": text[:MAX_PAYLOAD]})


def log(conn, *, case_id, owning_agent, action, payload, reason=None, user=DEMO_USER) -> dict:
    row = {
        "ts": datetime.now(UTC).isoformat(timespec="seconds"),
        "user": user,
        "case_id": case_id,
        "owning_agent": owning_agent,
        "action": action,
        "payload": payload,
        "reason": reason,
    }
    _table(conn).execute(
        f"INSERT INTO audit ({', '.join(FIELDS)}) VALUES ({', '.join('?' * len(FIELDS))})",
        [capped(v) if k == "payload" else v for k, v in row.items()],
    )
    conn.commit()
    return row


def rows(conn, case_id: str) -> list[dict]:
    cur = _table(conn).execute(
        f"SELECT {', '.join(FIELDS)} FROM audit WHERE case_id = ? ORDER BY id", (case_id,)
    )
    return [dict(zip(FIELDS, r)) | {"payload": json.loads(r[5])} for r in cur]
