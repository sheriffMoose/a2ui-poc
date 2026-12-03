"""Data tools over the case store (also the ADK drafter's tools), plus draft_section."""

import json
import os
import sqlite3
from pathlib import Path

from app.sar import drafter, store, validator

DB_PATH = os.environ.get("SAR_DB", str(Path(__file__).resolve().parents[2] / "sar.db"))
conn: sqlite3.Connection | None = None  # tests swap in an in-memory db

# Which transactions count toward "total suspicious" for each typology.
SUSPICIOUS = {
    "structuring": lambda t: t["type"] == "cash_deposit" and 9000 <= t["amount"] < 10000,
    "rapid_movement": lambda t: t["type"] == "wire" and t["amount"] >= 10000,
    "funnel": lambda t: t["counterparty"].startswith("Individual ") or t["amount"] >= 10000,
}


def db() -> sqlite3.Connection:
    global conn
    if conn is None:
        conn = store.init_db(DB_PATH)
    return conn


def get_case(case_id: str) -> dict:
    """Returns the case: subjects (with kyc_id), accounts, alerts and all transactions."""
    return store.get_case(db(), case_id)


def list_transactions(case_id: str, filters: dict | None = None) -> list[dict]:
    """Lists case transactions; filters: type, direction, min/max_amount, date_from/date_to."""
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
    """Returns the KYC record of a subject (e.g. S001): occupation, expected activity, kyc_id."""
    for (data,) in db().execute("SELECT data FROM cases"):
        for s in json.loads(data)["subjects"]:
            if s["subject_id"] == subject_id:
                return s
    raise KeyError(subject_id)


def summarize_activity(case_id: str) -> dict:
    """Returns totals in/out, total suspicious, date range, transaction count, counterparties."""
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


def draft_section(section: str, case_id: str, instructions: str | None = None) -> dict:
    """Drafts one section (mock or live) and validates it against the case."""
    case = get_case(case_id)
    text, model = drafter.draft(section, case, instructions)
    return {"text": text, "model": model, "claims": validator.validate(text, case)}
