"""orchestrator: `open CASE-xxx` -> case summary + each specialist's panel (after the guard);
actions are validated, audited and routed to the agent that owns the surface."""

import asyncio
import logging
import os
import re

from a2a.types import AgentSkill
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from aml.common import db, llm, service
from aml.orchestrator import audit, client, guard, ui

logger = logging.getLogger(__name__)
PORT = 10100
SKILLS = [
    AgentSkill(
        id="aml_workspace",
        name="AML investigator workspace",
        description="`open CASE-xxx` renders every agent's panel for the case; routes actions.",
        tags=["aml"],
    )
]
SPECIALISTS = [
    "kyc",
    "screening",
]
TIMEOUT = float(os.environ.get("SPECIALIST_TIMEOUT_S", "5"))
CATALOGS = [BasicCatalog()]  # the orchestrator's own catalogs
SPECIALIST_CATALOGS = [BasicCatalog()]  # specialists may only use the basic catalog
CASE_ID = re.compile(r"CASE-\d{3}")
ownership = guard.Ownership()


async def export_audit(request: Request) -> JSONResponse:
    """GET /audit/{case_id}: the case's audit trail as a JSON download."""
    case_id = request.path_params["case_id"]
    if not CASE_ID.fullmatch(case_id):
        return JSONResponse({"error": "unknown case"}, status_code=404)
    return JSONResponse(
        audit.rows(db.get(), case_id),
        headers={"Content-Disposition": f'attachment; filename="audit-{case_id}.json"'},
    )


ROUTES = [Route("/audit/{case_id}", export_audit)]


def app():
    return service.build("orchestrator", PORT, SKILLS, handle, catalogs=CATALOGS, routes=ROUTES)


def get_case(case_id: str) -> dict | None:
    row = (
        db.get()
        .execute(
            "SELECT case_id, title, name AS subject FROM cases JOIN customers ON subject_id ="
            " customer_id WHERE case_id = ?",
            (case_id,),
        )
        .fetchone()
    )
    return dict(row) if row else None


def relay(agent: str, case_id: str, messages: list[dict], catalogs) -> list[dict]:
    """The agent's messages that pass the guard; the rest are audited as rejected_ui."""
    accepted, rejected = ownership.accept(agent, messages, catalogs)
    for r in rejected:
        audit.log(db.get(), case_id=case_id, owning_agent=agent, action="rejected_ui",
                  payload=r["message"], reason=r["reason"])  # fmt: skip
    return accepted


async def handle(text: str | None, action: dict | None, capabilities: dict) -> list[dict] | str:
    if action:
        return await route(action, capabilities)
    match = re.fullmatch(r"open (CASE-\d{3})", text or "")
    if not match:
        return "Say `open CASE-001`."
    case_id = match.group(1)
    if (case := get_case(case_id)) is None:
        return f"Unknown case {case_id}."
    text = await asyncio.to_thread(llm.write, "case_summary", {"case_id": case_id, "case": case})
    out = relay("orchestrator", case_id, [ui.summary(case, text)], CATALOGS)
    results = await asyncio.gather(
        *(
            client.call_agent(n, text=f"open {case_id}", capabilities=capabilities, timeout=TIMEOUT)
            for n in SPECIALISTS
        ),
        return_exceptions=True,
    )
    for name, result in zip(SPECIALISTS, results):
        if isinstance(result, BaseException):
            logger.warning("%s failed: %r", name, result)  # Task 3 turns this into an error card
            continue
        out += relay(name, case_id, result, SPECIALIST_CATALOGS)
    return out


async def route(action: dict, capabilities: dict) -> list[dict]:
    surface_id = action.get("surfaceId")
    found = CASE_ID.search(surface_id) if isinstance(surface_id, str) else None
    case_id = found.group(0) if found else None
    owner = ownership.owner(surface_id) if isinstance(surface_id, str) else None

    def reject(reason: str) -> list[dict]:
        logger.warning("Rejected action: %s", reason)
        audit.log(db.get(), case_id=case_id, owning_agent=owner, action="rejected_action",
                  payload=action, reason=reason)  # fmt: skip
        return []

    if owner is None:
        return reject(f"no owner for surface {surface_id!r}")
    if owner != "orchestrator" and owner not in client.ALLOWLIST:
        return reject(f"owner {owner} is not on the allowlist")
    try:
        action = guard.parse_action(action)
    except ValueError as e:
        return reject(str(e))
    if (handler := guard.ACTION_CONTEXTS[action["name"]][0]) != owner:
        return reject(f"action {action['name']} belongs to {handler}, surface owner is {owner}")
    audit.log(db.get(), case_id=case_id, owning_agent=owner, action=action["name"], payload=action,
              reason=action["context"].get("reason"))  # fmt: skip
    if owner == "orchestrator":
        return []  # orchestrator-owned actions (Retry, node click, disposition) come in later slices
    try:
        reply = await client.call_agent(
            owner, action=action, capabilities=capabilities, timeout=TIMEOUT
        )
    except Exception:
        logger.exception("Forwarding %s to %s failed", action["name"], owner)
        audit.log(db.get(), case_id=case_id, owning_agent=owner, action="forward_failed",
                  payload=action, reason="agent unreachable or timed out")  # fmt: skip
        return []
    if not reply:  # the owner refused the action (unknown hit, stale state, ...)
        audit.log(db.get(), case_id=case_id, owning_agent=owner, action="forward_refused",
                  payload=action, reason="owner returned no UI")  # fmt: skip
    return relay(owner, case_id, reply, SPECIALIST_CATALOGS)
