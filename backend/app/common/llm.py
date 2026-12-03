"""LLM-written text: canned per prompt key and case in LLM_MODE=mock (default), one ADK call live."""

import asyncio
import logging
import os

PROMPTS = {
    "case_summary": "Write a three-sentence case summary for an AML investigator. Plain prose, no"
    " Markdown or HTML, no disposition recommendation. Case: {case}",
    "media_summary": "In two sentences, tell an AML investigator what these news hits say about"
    " the case subject and counterparties and whether they look adverse. Plain prose, no Markdown"
    " or HTML. Hits: {articles}",
}
MOCK = {
    "case_summary": {
        "CASE-001": "John Smith is a salaried teacher whose account shows payroll credits, rent"
        " and grocery spending in line with his profile. The alert came from a name match"
        " against a watchlist entry. No unusual counterparties appear in the period.",
        "CASE-002": "Marek Halloran directs an import/export company whose account pays a"
        " shipping firm in Veridia twice a month. One counterparty name closely resembles a"
        " sanctioned shipping company. Payments are within the expected volume.",
        "CASE-003": "Dana Whitlock is a freelance designer whose monthly turnover is many times"
        " the volume declared at onboarding. Funds arrive from a consultancy and a remittance"
        " service and leave for a digital asset exchange. The KYC profile is overdue for refresh.",
    },
    "media_summary": {
        "CASE-001": "No news articles mention the subject or the case counterparties.",
        "CASE-002": "Two articles link counterparty Corvane Shipping Ltd to a sanctioned Veridian"
        " shipper, one naming the subject as a trading partner. Both look adverse and relevant.",
        "CASE-003": "Two articles share names with the case (a runner called Dana Whitlock and the"
        " Sable Ridge hiking trail) but describe unrelated people and places. Neither looks adverse.",
    },
}
logger = logging.getLogger(__name__)


async def write_bounded(prompt_key: str, context: dict, timeout: float, fallback: str) -> str:
    """write() off the event loop, or `fallback` if it fails or takes longer than `timeout` s.
    A timed-out call keeps running in its thread; only the wait is bounded."""
    # shortcut: timed-out threads keep running (to_thread can't be cancelled) and hold a pool
    # worker until the LLM call returns; give write_live its own client timeout if that bites.
    try:
        return await asyncio.wait_for(asyncio.to_thread(write, prompt_key, context), timeout)
    except Exception as e:  # noqa: BLE001 - a live LLM failure must not sink the reply
        logger.warning("LLM %s failed: %r", prompt_key, e)
        return fallback


def write(prompt_key: str, context: dict) -> str:
    if os.environ.get("LLM_MODE", "mock") == "mock":
        return MOCK[prompt_key][context["case_id"]]
    return write_live(PROMPTS[prompt_key].format(**context))


def write_live(prompt: str) -> str:
    from google.adk.agents import LlmAgent
    from google.adk.models.lite_llm import LiteLlm
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    agent = LlmAgent(name="writer", model=LiteLlm(model=os.environ["LLM_MODEL"]))
    runner = InMemoryRunner(agent=agent, app_name="aml")
    session = runner.session_service.create_session_sync(app_name="aml", user_id="writer")
    text = ""
    for event in runner.run(
        user_id="writer",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text=prompt)]),
    ):
        if event.is_final_response() and event.content and event.content.parts:
            text = "".join(p.text or "" for p in event.content.parts)
    return text.strip()
