"""kyc_agent: `open CASE-xxx` -> the KYC panel; action `flag_kyc_refresh` -> refresh flagged."""

import re

from a2a.types import AgentSkill

from app.aml.kyc import tools, ui

PORT = 10102
SKILLS = [
    AgentSkill(
        id="kyc_profile",
        name="KYC profile",
        description="`open CASE-xxx` renders the KYC panel; the flag_kyc_refresh action flags it.",
        tags=["aml", "kyc"],
    )
]


def known(case_id) -> bool:
    try:
        tools.profile(case_id)
        return True
    except KeyError:
        return False


async def handle(text: str | None, action: dict | None, capabilities: dict) -> list[dict]:
    if action:
        case_id = (action.get("context") or {}).get("caseId")
        ok = action.get("name") == "flag_kyc_refresh" and action.get("surfaceId") == ui.surface_id(
            case_id
        )
        if not (ok and known(case_id)):
            return []
        return [ui.flagged_update(case_id, tools.flag_refresh(case_id))]
    match = re.fullmatch(r"open (CASE-\d{3})", text or "")
    if not match or not known(case_id := match.group(1)):
        return []
    return [
        ui.panel(
            case_id,
            tools.profile(case_id),
            tools.expected_vs_actual(case_id),
            tools.flagged_at(case_id),
        )
    ]
