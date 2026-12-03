"""Data tools over the case store (later exposed to the ADK drafter)."""

import json
import sqlite3
from pathlib import Path

from sar import store

DB_PATH = str(Path(__file__).resolve().parent.parent / "sar.db")
conn: sqlite3.Connection | None = None  # tests swap in an in-memory db

# Which transactions count toward "total suspicious" for each typology.
SUSPICIOUS = {
    "structuring": lambda t: t["type"] == "cash_deposit" and 9000 <= t["amount"] < 10000,
    "rapid_movement": lambda t: t["type"] == "wire" and t["amount"] >= 10000,
    "funnel": lambda t: t["counterparty"].startswith("Individual ") or t["amount"] >= 10000,
}


def _db() -> sqlite3.Connection:
    global conn
    if conn is None:
        conn = store.init_db(DB_PATH)
    return conn


def get_case(case_id: str) -> dict:
    row = _db().execute("SELECT data FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    if row is None:
        raise KeyError(case_id)
    return json.loads(row[0])


def list_transactions(case_id: str, filters: dict | None = None) -> list[dict]:
    f = filters or {}
    return [
        t
        for t in get_case(case_id)["transactions"]
        if ("type" not in f or t["type"] == f["type"])
        and ("direction" not in f or t["direction"] == f["direction"])
        and ("min_amount" not in f or t["amount"] >= f["min_amount"])
        and ("max_amount" not in f or t["amount"] <= f["max_amount"])
        and ("date_from" not in f or t["date"] >= f["date_from"])
        and ("date_to" not in f or t["date"] <= f["date_to"])
    ]


def get_kyc(subject_id: str) -> dict:
    for (data,) in _db().execute("SELECT data FROM cases"):
        for s in json.loads(data)["subjects"]:
            if s["subject_id"] == subject_id:
                return s
    raise KeyError(subject_id)


def summarize_activity(case_id: str) -> dict:
    case = get_case(case_id)
    txns = case["transactions"]
    is_suspicious = SUSPICIOUS[case["typology"]]
    return {
        "total_in": round(sum(t["amount"] for t in txns if t["direction"] == "in"), 2),
        "total_out": round(sum(t["amount"] for t in txns if t["direction"] == "out"), 2),
        "total_suspicious": round(sum(t["amount"] for t in txns if is_suspicious(t)), 2),
        "date_from": min(t["date"] for t in txns),
        "date_to": max(t["date"] for t in txns),
        "txn_count": len(txns),
        "counterparties": sorted({t["counterparty"] for t in txns}),
    }
