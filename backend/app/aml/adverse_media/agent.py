"""adverse_media_agent: `open CASE-xxx` -> news hits for the subject and counterparties;
action `mark_article` -> the investigator's Relevant / Not relevant mark, stored here."""

import re

from a2a.types import AgentSkill

from app.aml.adverse_media import tools, ui
from app.common import llm

PORT = 10103
SUMMARY_TIMEOUT_S = 3.0  # inside the orchestrator's 5 s budget for this whole panel
FALLBACK = "Summary unavailable (the summary model did not answer)."
SKILLS = [
    AgentSkill(
        id="adverse_media",
        name="Adverse media",
        description="`open CASE-xxx` renders news hits; the mark_article action records relevance.",
        tags=["aml", "adverse-media"],
    )
]


async def handle(text: str | None, action: dict | None, capabilities: dict) -> list[dict]:
    if action:
        ctx = action.get("context") or {}
        case_id, article_id = ctx.get("caseId"), ctx.get("articleId")
        ok = (
            action.get("name") == "mark_article"
            and action.get("surfaceId") == ui.surface_id(case_id)
            and isinstance(ctx.get("relevant"), bool)
            and article_id in {a["article_id"] for a in tools.search(case_id)}
        )
        if not ok:
            return []
        return [
            ui.mark_update(case_id, article_id, tools.mark(case_id, article_id, ctx["relevant"]))
        ]
    match = re.fullmatch(r"open (CASE-\d{3})", text or "")
    if not match or not tools.names(case_id := match.group(1)):
        return []
    articles = tools.search(case_id)
    hits = [{k: a[k] for k in ("title", "matched", "adverse_terms")} for a in articles]
    summary = await llm.write_bounded(
        "media_summary", {"case_id": case_id, "articles": hits}, SUMMARY_TIMEOUT_S, FALLBACK
    )
    return [ui.panel(case_id, summary, articles, tools.marks(case_id))]
