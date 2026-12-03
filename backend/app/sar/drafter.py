"""Writes SAR section text: canned drafts in LLM_MODE=mock (default), ADK `sar_drafter` in live."""

import os

from app.sar import mock_drafts

PROMPT_VERSION = "sar-v1"
INSTRUCTION = """You draft one section of a Suspicious Activity Report (SAR) narrative for a bank
investigator. Read the case with your tools before writing. Every amount, date and count you state
must cite the transactions that prove it, written as [TXN-000123]; facts from the customer profile
cite the KYC record, written as [KYC-S001]. A stated amount must equal one cited transaction or the
sum of the cited transactions, and a count must equal the number of cited transactions. Write
figures only in these formats so they can be checked: amounts as $1,234.56, dates as YYYY-MM-DD,
counts as digits followed by deposits, transfers, wires or transactions (e.g. "14 deposits"). Every
sentence that states a figure must cite its IDs in that same sentence. Write plain prose in short
sentences: no Markdown, no HTML, no headings. Return only the section text."""
SECTION_GOALS = {
    "who": "the subject, occupation, expected activity and account",
    "what": "the suspicious activity and its totals",
    "when": "when the activity started, ended, and its month-by-month timeline",
    "where": "the account, branches and counterparties involved",
    "why": "why the activity is suspicious compared with the KYC profile",
    "how": "how the scheme worked, with concrete example transactions",
    "summary": "a short summary and the filing recommendation",
}


def draft(section: str, case: dict, instructions: str | None) -> tuple[str, str]:
    if os.environ.get("LLM_MODE", "mock") == "mock":
        cid = case["case_id"]
        # Regenerating a section with no REGENERATED entry returns the original draft.
        text = instructions and mock_drafts.REGENERATED.get(cid, {}).get(section)
        return text or mock_drafts.MOCK[cid][section], "mock"
    return draft_live(section, case, instructions), os.environ["LLM_MODEL"]


def build_agent():
    from google.adk.agents import LlmAgent
    from google.adk.models.lite_llm import LiteLlm

    from app.sar import tools  # tools imports drafter, so import it late

    return LlmAgent(
        name="sar_drafter",
        model=LiteLlm(model=os.environ["LLM_MODEL"]),
        tools=[tools.get_case, tools.list_transactions, tools.get_kyc, tools.summarize_activity],
        instruction=INSTRUCTION,
    )


def draft_live(section: str, case: dict, instructions: str | None) -> str:
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    runner = InMemoryRunner(agent=build_agent(), app_name="sar")
    session = runner.session_service.create_session_sync(app_name="sar", user_id="drafter")
    prompt = f"Case {case['case_id']}. Write the '{section}' section: {SECTION_GOALS[section]}."
    if instructions:
        prompt += f" Investigator instruction: {instructions}"
    text = ""
    for event in runner.run(
        user_id="drafter",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text=prompt)]),
    ):
        if event.is_final_response() and event.content and event.content.parts:
            text = "".join(p.text or "" for p in event.content.parts)
    return text.strip()
