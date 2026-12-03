"""Adverse media tools: fuzzy entity search over the news seed, relevance, investigator marks."""

import re
from datetime import UTC, datetime

from rapidfuzz import fuzz, utils

from aml.common import db

MATCH = 85  # token_sort_ratio at or above this is an entity hit
# Legal-form and business-type words carry no identity ("Sable Ridge Consulting" ~ "Sable Ridge").
GENERIC = {"ltd", "limited", "inc", "llc", "plc", "co", "corp", "group", "consulting"}
ADVERSE = ["sanction", "launder", "fraud", "detain", "warn", "seize", "charged"]  # word prefixes
NO_ADVERSE_FACTOR = 0.25  # a name hit in an article with no adverse terms is weak evidence


def core(name: str) -> str:
    return " ".join(w for w in utils.default_process(name).split() if w not in GENERIC)


def names(case_id: str) -> list[str]:
    """The case subject and its counterparties."""
    conn = db.get()
    subject = conn.execute(
        "SELECT name FROM customers JOIN cases ON subject_id = customer_id WHERE case_id = ?",
        (case_id,),
    ).fetchall()
    parties = conn.execute("SELECT name FROM counterparties WHERE case_id = ?", (case_id,))
    return [r[0] for r in subject + parties.fetchall()]


def search(case_id: str) -> list[dict]:
    """Articles with an entity hit, best match first, each with its relevance score (0-100)."""
    out = []
    for article in db.news():
        score, entity, name = max(
            ((fuzz.token_sort_ratio(core(e), core(n)), e, n)
             for e in article["entities"] for n in names(case_id)),
            default=(0, None, None),
        )  # fmt: skip
        if score < MATCH:
            continue
        text = f"{article['title']} {article['body']}".lower()
        terms = [t for t in ADVERSE if re.search(rf"\b{t}", text)]
        out.append(
            article
            | {
                "match_score": round(score, 1),
                "matched": [entity, name],
                "adverse_terms": terms,
                "relevance": round(score * (1 if terms else NO_ADVERSE_FACTOR)),
            }
        )
    return sorted(out, key=lambda a: -a["relevance"])


def _marks():
    conn = db.get()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS media_marks (case_id TEXT, article_id TEXT, relevant INTEGER,"
        " marked_at TEXT, PRIMARY KEY (case_id, article_id))"
    )
    return conn


def marks(case_id: str) -> dict[str, dict]:
    rows = _marks().execute(
        "SELECT article_id, relevant, marked_at FROM media_marks WHERE case_id = ?", (case_id,)
    )
    return {r[0]: {"relevant": bool(r[1]), "marked_at": r[2]} for r in rows}


def mark(case_id: str, article_id: str, relevant: bool) -> dict:
    conn = _marks()
    ts = datetime.now(UTC).isoformat(timespec="seconds")
    conn.execute(
        "INSERT OR REPLACE INTO media_marks VALUES (?, ?, ?, ?)",
        (case_id, article_id, int(relevant), ts),
    )
    conn.commit()
    return marks(case_id)[article_id]
