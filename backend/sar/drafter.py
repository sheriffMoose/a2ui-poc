"""Writes SAR section text. LLM_MODE=mock (default) returns fixed text; live mode lands in Task 3."""

import os

PROMPT_VERSION = "sar-v1"


def draft(section: str, case: dict, instructions: str | None) -> tuple[str, str]:
    if os.environ.get("LLM_MODE", "mock") != "mock":
        raise NotImplementedError("live drafting (ADK LlmAgent) lands in Task 3")
    if section != "who":
        raise NotImplementedError(f"mock text for {section!r} lands in Task 3")
    s, txn = case["subjects"][0], case["transactions"][0]
    text = (
        f"The subject is {s['name']} ({s['occupation']}), whose expected activity is "
        f'"{s["expected_activity"]}" [{s["kyc_id"]}]. '
        f"The subject holds account {txn['account_id']}, which carried the first reviewed "
        f"transaction on {txn['date']} [{txn['txn_id']}]."
    )
    return text, "mock"
