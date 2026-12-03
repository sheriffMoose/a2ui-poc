"""Screening tools: fuzzy name matching against the watchlist, and adjudications of the hits."""

import json
from datetime import UTC, datetime

from rapidfuzz import fuzz, utils

from app.common import db

HIT, POSSIBLE = 90, 80  # token_sort_ratio thresholds: >= 90 hit, 80-89 possible hit, < 80 none
DECISIONS = {"true_match": "True match", "false_match": "False match", "needs_info": "Needs info"}


def level(score: float) -> str | None:
    return "hit" if score >= HIT else "possible" if score >= POSSIBLE else None


def parties(case_id: str) -> list[dict]:
    """The case subject and its counterparties, as {id, role, name, dob, nationality}."""
    conn = db.get()
    subject = conn.execute(
        "SELECT customer_id AS id, 'Customer' AS role, name, dob, nationality FROM customers"
        " JOIN cases ON subject_id = customer_id WHERE case_id = ?",
        (case_id,),
    ).fetchall()
    counterparties = conn.execute(
        "SELECT counterparty_id AS id, 'Counterparty' AS role, name, NULL AS dob,"
        " country AS nationality FROM counterparties WHERE case_id = ? ORDER BY counterparty_id",
        (case_id,),
    ).fetchall()
    return [dict(r) for r in subject + counterparties]


def screen(case_id: str) -> list[dict]:
    """Every party x watchlist entry scoring >= 80 on name or an alias, best score first."""
    entries = [dict(r) for r in db.get().execute("SELECT * FROM watchlist ORDER BY entry_id")]
    hits = []
    for party in parties(case_id):
        for entry in entries:
            names = [entry["name"], *json.loads(entry["aliases"] or "[]")]
            score, matched = max(
                (fuzz.token_sort_ratio(party["name"], n, processor=utils.default_process), n)
                for n in names
            )
            if not level(score):
                continue
            # A field differs only when both sides have it (counterparties have no DOB).
            differs = [
                f for f in ("dob", "nationality") if party[f] and entry[f] and party[f] != entry[f]
            ]
            hits.append(
                {
                    "hit_id": f"{party['id']}:{entry['entry_id']}",
                    "party": party,
                    "entry": entry | {"matched_name": matched},
                    "score": round(score, 1),
                    "level": level(score),
                    "differs": differs,
                }
            )
    return sorted(hits, key=lambda h: -h["score"])


def _table():
    conn = db.get()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS adjudications (case_id TEXT, hit_id TEXT, decision TEXT,"
        " reason TEXT, ts TEXT, PRIMARY KEY (case_id, hit_id))"
    )
    return conn


def adjudications(case_id: str) -> dict[str, dict]:
    rows = _table().execute("SELECT * FROM adjudications WHERE case_id = ?", (case_id,))
    return {r["hit_id"]: dict(r) for r in rows}


def adjudicate(case_id: str, hit_id: str, decision: str, reason: str) -> dict:
    """Records (or replaces) the decision on one hit; the audit trail keeps every change."""
    conn = _table()
    ts = datetime.now(UTC).isoformat(timespec="seconds")
    conn.execute(
        "INSERT OR REPLACE INTO adjudications VALUES (?, ?, ?, ?, ?)",
        (case_id, hit_id, decision, reason, ts),
    )
    conn.commit()
    return adjudications(case_id)[hit_id]


def tally(hits: list[dict], done: dict) -> dict:
    """Hits with no decision yet, and hits whose (latest) decision is needs_info."""
    return {
        "unadjudicated": sum(h["hit_id"] not in done for h in hits),
        "needs_info": sum(done.get(h["hit_id"], {}).get("decision") == "needs_info" for h in hits),
    }


def status(case_id: str) -> dict:
    """tally + hit_names: counterparties with a hit or possible hit not adjudicated false_match."""
    hits, done = screen(case_id), adjudications(case_id)
    names = [
        h["party"]["name"]
        for h in hits
        if h["party"]["role"] == "Counterparty"
        and done.get(h["hit_id"], {}).get("decision") != "false_match"
    ]
    return tally(hits, done) | {"hit_names": list(dict.fromkeys(names))}
