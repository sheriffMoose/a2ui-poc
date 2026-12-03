"""screening_agent: `open CASE-xxx` -> the hit-adjudication panel; `status CASE-xxx` -> JSON text
{"unadjudicated": n, "needs_info": m, "hit_names": [..]}; action `adjudicate_hit` (decision + required reason) -> stored, panel updated."""

import json
import re

from a2a.types import AgentSkill

from app.aml.screening import tools, ui

PORT = 10101
SKILLS = [
    AgentSkill(
        id="screening",
        name="Watchlist screening",
        description="`open CASE-xxx` renders the hit-adjudication panel; adjudicate_hit records a"
        ' decision; `status CASE-xxx` returns {"unadjudicated": n, "needs_info": m, "hit_names": [..]}.',
        tags=["aml", "screening"],
    )
]


def known(case_id) -> bool:
    return bool(isinstance(case_id, str) and tools.parties(case_id))


def adjudicate(action: dict) -> list[dict]:
    c = action.get("context") or {}
    case_id, reason = c.get("caseId"), c.get("reason")
    if not (
        action.get("name") == "adjudicate_hit"
        and known(case_id)
        and action.get("surfaceId") == ui.surface_id(case_id)
        and c.get("decision") in tools.DECISIONS
        and isinstance(reason, str)
        and reason.strip()
    ):
        return []
    hits = tools.screen(case_id)
    i = next((i for i, h in enumerate(hits) if h["hit_id"] == c.get("hitId")), None)
    if i is None:
        return []
    a = tools.adjudicate(case_id, hits[i]["hit_id"], c["decision"], reason.strip())
    return ui.adjudicated(case_id, i, a, hits, tools.adjudications(case_id))


async def handle(text: str | None, action: dict | None, capabilities: dict) -> list[dict] | str:
    if action:
        return adjudicate(action)
    match = re.fullmatch(r"(open|status) (CASE-\d{3})", text or "")
    if not match or not known(case_id := match.group(2)):
        return []
    if match.group(1) == "status":
        return json.dumps(tools.status(case_id))
    return [ui.panel(case_id, tools.screen(case_id), tools.adjudications(case_id))]
