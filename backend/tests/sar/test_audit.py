from app.sar import store


def test_log_action_fields(db):
    row = store.log_action(
        db, case_id="CASE-001", section="who", action="approve", before="draft", after="approved"
    )
    assert set(row) >= {
        "ts", "user", "case_id", "section", "action", "before", "after", "diff", "note", "model",
        "prompt_version",
    }  # fmt: skip
    assert row["user"] == "demo.investigator"
    assert row["ts"].startswith("20") and "T" in row["ts"]
    assert store.audit_rows(db, "CASE-001") == [row]
