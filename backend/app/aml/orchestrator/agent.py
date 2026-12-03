"""orchestrator: `open CASE-xxx` -> case summary + each specialist's panel (after the guard);
actions are validated, audited and routed to the agent that owns the surface."""

import asyncio
import json
import logging
import os
import re
import sqlite3

import httpx
from a2a.types import AgentSkill
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.aml.catalog.builder import AML_CATALOG, AML_ID
from app.aml.orchestrator import audit, client, disposition, guard, network, ui
from app.common import db, llm, service
from app.common.a2ui import update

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
    "adverse_media",
    "screening",
]
TIMEOUT = float(os.environ.get("SPECIALIST_TIMEOUT_S", "5"))
SUMMARY_FALLBACK = "Case summary unavailable (the summary model did not answer)."
CATALOGS = [BasicCatalog(), AML_CATALOG]  # the orchestrator's own catalogs
SPECIALIST_CATALOGS = [BasicCatalog()]  # specialists may only use the basic catalog
CASE_ID = re.compile(r"CASE-\d{3}")
ownership = guard.Ownership()


ROUTER = APIRouter()


@ROUTER.get("/audit/{case_id}")
async def export_audit(case_id: str) -> JSONResponse:
    """The case's audit trail as a JSON download."""
    if not CASE_ID.fullmatch(case_id):
        return JSONResponse({"error": "unknown case"}, status_code=404)
    return JSONResponse(
        audit.rows(db.get(), case_id),
        headers={"Content-Disposition": f'attachment; filename="audit-{case_id}.json"'},
    )


def app(**kw):
    """kw: `base_url` / `cors` for service.build (main.py mounts it under a prefix)."""
    return service.build(
        "orchestrator", PORT, SKILLS, handle, catalogs=CATALOGS, router=ROUTER, streaming=True, **kw
    )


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


def failure(e: BaseException) -> str:
    if isinstance(e, TimeoutError):
        return f"No answer within {TIMEOUT:g} s."
    if isinstance(e, httpx.ConnectError):
        return "The agent is unreachable (connection refused)."
    return f"The agent failed ({type(e).__name__})."


async def specialist(name: str, case_id: str, capabilities: dict, retry=False) -> list[dict]:
    """`open <case>` on one specialist: its panel or an error card. A Retry comes from a page
    that shows the card, so it updates the card or deletes it; an open may be a fresh page."""
    error_id = ui.error_id(name, case_id)
    retrying = retry and ownership.owner(error_id) == "orchestrator"
    try:
        reply = await client.call_agent(
            name, text=f"open {case_id}", capabilities=capabilities, timeout=TIMEOUT
        )
    except Exception as e:  # noqa: BLE001 - any failure becomes this agent's error card
        logger.warning("%s failed: %r", name, e)
        if retrying:  # still failing: refresh the card, never a second surface
            return relay(
                "orchestrator", case_id, [update(error_id, "/reason", failure(e))], CATALOGS
            )
        return relay("orchestrator", case_id, [ui.error_card(name, case_id, failure(e))], CATALOGS)
    out = relay(name, case_id, reply, SPECIALIST_CATALOGS)
    if retrying:
        out = relay("orchestrator", case_id, [ui.delete(error_id)], CATALOGS) + out
    return out


async def screening_status(case_id: str, capabilities: dict) -> dict | None:
    """Screening's `status` reply {unadjudicated, needs_info, hit_names}, None if unavailable."""
    try:
        parts = await client.call_parts(
            "screening", text=f"status {case_id}", capabilities=capabilities, timeout=TIMEOUT
        )
        status = json.loads(next(p.text for p in parts if p.text))
    except Exception as e:  # noqa: BLE001 - callers degrade (no red nodes, disposition blocked)
        logger.warning("screening status failed: %r", e)
        return None
    return status if isinstance(status, dict) else None


async def hit_names(case_id: str, capabilities: dict) -> list[str] | None:
    """Counterparty names with an open screening hit, None if unavailable."""
    names = (await screening_status(case_id, capabilities) or {}).get("hit_names")
    if not isinstance(names, list):
        return None
    return [n for n in names if isinstance(n, str)]


async def get_disposition(case_id: str, capabilities: dict) -> list[dict]:
    g = disposition.gate(await screening_status(case_id, capabilities))
    return relay("orchestrator", case_id, [disposition.surface(case_id, g, disposition.get(case_id))],
                 CATALOGS)  # fmt: skip


async def refresh_gate(case_id: str, capabilities: dict) -> list[dict]:
    """After an adjudication: the disposition surface's gate, if this page has one open."""
    sid = disposition.surface_id(case_id)
    if ownership.owner(sid) != "orchestrator":
        return []
    g = disposition.gate(await screening_status(case_id, capabilities))
    return relay("orchestrator", case_id, [update(sid, "/gate", g)], CATALOGS)


async def dispose(case_id: str, action: dict, capabilities: dict) -> list[dict]:
    """Stores the disposition, then audits it; a refusal (screening gate, already decided) is
    audited `disposition_blocked` and the surface is brought up to date so it isn't silent."""
    c, sid = action["context"], disposition.surface_id(case_id)
    g = disposition.gate(await screening_status(case_id, capabilities))
    out = [update(sid, "/gate", g)]
    try:
        if not disposition.allowed(c["decision"], g):
            raise PermissionError(f"{c['decision']} blocked: {g['status']}")
        row = disposition.save(case_id, c["decision"], c["reason"])
    except (PermissionError, sqlite3.IntegrityError) as e:
        why = str(e) if isinstance(e, PermissionError) else f"{case_id} is already decided"
        logger.warning("Disposition blocked: %s", why)
        audit.log(db.get(), case_id=case_id, owning_agent="orchestrator",
                  action="disposition_blocked", payload=action, reason=why)  # fmt: skip
        if decided := disposition.get(case_id):
            out += disposition.decided(case_id, decided)
        return relay("orchestrator", case_id, out, CATALOGS)
    audit.log(db.get(), case_id=case_id, owning_agent="orchestrator", action="disposition",
              payload=action, reason=c["reason"])  # fmt: skip
    return relay("orchestrator", case_id, out + disposition.decided(case_id, row), CATALOGS)


async def get_counterparties(case_id: str, capabilities: dict) -> list[dict]:
    names = await hit_names(case_id, capabilities)
    graph = network.get_counterparties(case_id, names or [])
    return relay("orchestrator", case_id, [network.surface(case_id, graph, names is not None)],
                 CATALOGS)  # fmt: skip


def renders_aml(capabilities: dict) -> bool:
    return AML_ID in (capabilities.get("1.0") or {}).get("supportedCatalogIds", [])


async def open_case(case: dict, capabilities: dict):
    """Yields the summary and each specialist's panel (or error card) as soon as each is ready."""
    case_id = case["case_id"]

    async def summary() -> list[dict]:
        text = await llm.write_bounded(
            "case_summary", {"case_id": case_id, "case": case}, TIMEOUT, SUMMARY_FALLBACK
        )
        return relay("orchestrator", case_id, [ui.summary(case, text)], CATALOGS)

    # specialist() turns each failure into an error card, so no branch can sink the others.
    jobs = [summary(), get_disposition(case_id, capabilities)]
    jobs += [specialist(n, case_id, capabilities) for n in SPECIALISTS]
    if renders_aml(capabilities):  # a renderer without the AML catalog gets no network
        jobs.append(get_counterparties(case_id, capabilities))
    for job in asyncio.as_completed(jobs):
        yield await job


async def handle(text: str | None, action: dict | None, capabilities: dict):
    if action:
        return await route(action, capabilities)
    match = re.fullmatch(r"open (CASE-\d{3})", text or "")
    if not match:
        return "Say `open CASE-001`."
    case_id = match.group(1)
    if (case := get_case(case_id)) is None:
        return f"Unknown case {case_id}."
    return open_case(case, capabilities)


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
    if action["name"] == "retry_agent":
        retried = action["context"]["agent"]
        if surface_id != ui.error_id(retried, case_id):
            return reject(f"retry of {retried} sent from surface {surface_id}")
    if action["name"] == "open_counterparty":
        drill = network.drilldown(case_id, action["context"]["nodeId"])
        if drill is None:
            return reject(f"node {action['context']['nodeId']} is not in case {case_id}")
    if action["name"] == "disposition":  # audited after the save (or its refusal)
        return await dispose(case_id, action, capabilities)
    audit.log(db.get(), case_id=case_id, owning_agent=owner, action=action["name"], payload=action,
              reason=action["context"].get("reason"))  # fmt: skip
    if action["name"] == "retry_agent":
        return await specialist(retried, case_id, capabilities, retry=True)
    if action["name"] == "open_counterparty":
        return relay("orchestrator", case_id, drill, CATALOGS)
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
    out = relay(owner, case_id, reply, SPECIALIST_CATALOGS)
    if owner == "screening" and reply:  # an adjudication may open (or close) the disposition gate
        out += await refresh_gate(case_id, capabilities)
    return out
