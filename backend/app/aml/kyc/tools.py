"""KYC tools over the case database: profile, expected vs actual activity, refresh flags."""

from datetime import UTC, datetime

from app.common import db

FLAG_RATIO = 2.0  # actual turnover at 2x the declared monthly volume or more is a KYC mismatch


def profile(case_id: str) -> dict:
    """The case subject's KYC record; KeyError for an unknown case."""
    row = (
        db.get()
        .execute(
            "SELECT customers.* FROM customers JOIN cases ON subject_id = customer_id WHERE case_id = ?",
            (case_id,),
        )
        .fetchone()
    )
    if row is None:
        raise KeyError(case_id)
    return dict(row)


def expected_vs_actual(case_id: str) -> dict:
    """Declared monthly volume vs the average monthly turnover (in + out) of the case's months."""
    expected = float(profile(case_id)["expected_monthly_volume"])
    total, months = (
        db.get()
        .execute(
            "SELECT COALESCE(SUM(amount), 0), COUNT(DISTINCT substr(date, 1, 7)) FROM transactions"
            " WHERE case_id = ?",
            (case_id,),
        )
        .fetchone()
    )
    actual = round(total / months, 2) if months else 0.0
    ratio = round(actual / expected, 2) if expected else 0.0
    return {
        "expected_monthly": expected,
        "actual_monthly_avg": actual,
        "ratio": ratio,
        "flag": ratio >= FLAG_RATIO,
    }


def _flags():
    conn = db.get()
    conn.execute("CREATE TABLE IF NOT EXISTS kyc_flags (case_id TEXT PRIMARY KEY, flagged_at TEXT)")
    return conn


def flagged_at(case_id: str) -> str | None:
    row = _flags().execute("SELECT flagged_at FROM kyc_flags WHERE case_id = ?", (case_id,))
    return (row.fetchone() or [None])[0]


def flag_refresh(case_id: str) -> str:
    conn = _flags()
    ts = datetime.now(UTC).isoformat(timespec="seconds")
    conn.execute("INSERT OR IGNORE INTO kyc_flags VALUES (?, ?)", (case_id, ts))
    conn.commit()
    return flagged_at(case_id)
