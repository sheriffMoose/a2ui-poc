from aml.orchestrator import audit


def test_log_writes_a_row_per_action(aml_db):
    audit.log(aml_db, case_id="CASE-001", owning_agent="kyc", action="flag_kyc_refresh",
              payload={"caseId": "CASE-001"})  # fmt: skip
    audit.log(aml_db, case_id="CASE-002", owning_agent="kyc", action="x", payload={})
    [row] = audit.rows(aml_db, "CASE-001")
    assert row["user"] == "demo.investigator"
    assert row["owning_agent"] == "kyc" and row["action"] == "flag_kyc_refresh"
    assert row["payload"] == {"caseId": "CASE-001"} and row["reason"] is None
    assert row["ts"].endswith("+00:00")


def test_payload_is_capped_at_10kb(aml_db):
    audit.log(
        aml_db, case_id="CASE-001", owning_agent="kyc", action="x", payload={"t": "a" * 50_000}
    )
    [row] = audit.rows(aml_db, "CASE-001")
    assert row["payload"]["truncated"] is True and len(row["payload"]["preview"]) == 10_240
