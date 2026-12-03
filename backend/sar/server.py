"""A2A server: answers `open CASE-xxx` with the case's A2UI v1.0 surface, and A2UI actions with
data-model updates."""

import asyncio
import logging
import os
import re

import uvicorn
from a2a.helpers.proto_helpers import get_data_parts, new_data_part, new_message, new_text_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from a2ui.a2a import (
    A2UI_MIME_TYPE,
    get_a2ui_agent_extension,
    renderer_capabilities_from_message,
    try_activate_a2ui_extension,
)
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.core.schema import ProtocolVersion
from a2ui.utils import validate_payload
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from sar import actions, store, tools, ui

logger = logging.getLogger(__name__)
PORT = int(os.environ.get("PORT", "10002"))

AGENT_CARD = AgentCard(
    name="SAR Narrative Review",
    description="Drafts and reviews SAR narratives (SYNTHETIC DATA – POC).",
    version="0.1.0",
    supported_interfaces=[
        AgentInterface(
            url=f"http://localhost:{PORT}/", protocol_binding="JSONRPC", protocol_version="1.0"
        )
    ],
    capabilities=AgentCapabilities(
        streaming=False,
        extensions=[
            get_a2ui_agent_extension(ProtocolVersion.V1_0, supported_catalog_ids=[ui.CATALOG_ID])
        ],
    ),
    default_input_modes=["text/plain", A2UI_MIME_TYPE],
    default_output_modes=["text/plain", A2UI_MIME_TYPE],
    skills=[
        AgentSkill(
            id="sar_review", name="SAR review", description="Open a case for review", tags=["aml"]
        )
    ],
)


def a2ui_part(messages: list[dict]):
    # create_a2ui_part takes one message; the v1.0 A2A extension spec wants `data` to be an array.
    part = new_data_part(messages, media_type=A2UI_MIME_TYPE)
    part.metadata.update({"mimeType": A2UI_MIME_TYPE})
    return part


def valid(messages: list[dict]) -> bool:
    """Outbound messages are checked against the v1.0 basic catalog; invalid ones are not sent."""
    try:
        validate_payload([BasicCatalog()], messages)
        return True
    except Exception:
        logger.exception("Dropping an invalid A2UI payload")
        return False


class SarExecutor(AgentExecutor):
    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        version = try_activate_a2ui_extension(context, AGENT_CARD)
        # No renderer capabilities on this turn means no A2UI in the reply (extension spec).
        if version is None or renderer_capabilities_from_message(context.message) is None:
            await event_queue.enqueue_event(
                new_text_message("This agent needs an A2UI v1.0 renderer.")
            )
            return
        # Renderer actions arrive as A2UI DataParts: data = [{"version": "1.0", "action": {...}}].
        a2ui_parts = [
            p
            for p in context.message.parts
            if dict(p.metadata.items()).get("mimeType") == A2UI_MIME_TYPE
        ]
        # Renderer errors arrive the same way: {"version": "1.0", "error": {...}}.
        messages = [
            m
            for data in get_data_parts(a2ui_parts)
            if isinstance(data, list)
            for m in data
            if isinstance(m, dict)
        ]
        clicked = [m["action"] for m in messages if "action" in m]
        errors = [m["error"] for m in messages if isinstance(m.get("error"), dict)]
        if clicked or errors:
            conn = tools.db()
            # Live drafting blocks: run it off the event loop (one action at a time per request).
            updates = [
                u for raw in clicked for u in await asyncio.to_thread(actions.handle, conn, raw)
            ]
            updates += [u for e in errors for u in actions.renderer_error(conn, e)]
            if not valid(updates):
                await event_queue.enqueue_event(
                    new_text_message("Internal error: invalid UI update.")
                )
                return
            await event_queue.enqueue_event(
                new_message(
                    [a2ui_part(updates)], context_id=context.context_id, task_id=context.task_id
                )
            )
            return
        match = re.fullmatch(r"open (CASE-\d{3})", context.get_user_input().strip())
        if not match:
            await event_queue.enqueue_event(new_text_message("Say `open CASE-001`."))
            return
        case_id = match.group(1)
        try:
            case = tools.get_case(case_id)
        except KeyError:
            await event_queue.enqueue_event(new_text_message(f"Unknown case {case_id}."))
            return
        conn = tools.db()
        sections = await asyncio.to_thread(actions.open_case, conn, case_id)
        msg = ui.create_surface(
            case,
            tools.summarize_activity(case_id),
            sections,
            store.audit_rows(conn, case_id),
            (actions.assembled(conn, case_id) or {}).get("markdown", ""),
        )
        if not valid([msg]):
            await event_queue.enqueue_event(new_text_message("Internal error: invalid UI."))
            return
        await event_queue.enqueue_event(
            new_message([a2ui_part([msg])], context_id=context.context_id, task_id=context.task_id)
        )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError


def attachment(name: str) -> dict:
    return {"Content-Disposition": f'attachment; filename="{name}"'}


def known_case(case_id: str) -> bool:
    try:
        tools.get_case(case_id)
        return True
    except KeyError:
        return False


async def audit(request: Request) -> Response:
    case_id = request.path_params["case_id"]
    if not known_case(case_id):
        return JSONResponse({"error": "unknown case"}, status_code=404)
    rows = store.audit_rows(tools.db(), case_id)
    return JSONResponse(rows, headers=attachment(f"audit-{case_id}.json"))


async def export(request: Request) -> Response:
    case_id, fmt = request.path_params["case_id"], request.query_params.get("format", "md")
    if not known_case(case_id):
        return JSONResponse({"error": "unknown case"}, status_code=404)
    conn = tools.db()
    doc = actions.assembled(conn, case_id)
    if doc is None:
        stale = actions.latest_assembly(conn, case_id) is not None
        error = "changed since assembly, re-assemble" if stale else "not assembled yet"
        return JSONResponse({"error": error}, status_code=409)
    if fmt == "json":
        return JSONResponse(doc, headers=attachment(f"sar-{case_id}.json"))
    if fmt == "md":
        return Response(doc["markdown"], media_type="text/markdown",
                        headers=attachment(f"sar-{case_id}.md"))  # fmt: skip
    return JSONResponse({"error": "format must be md or json"}, status_code=400)


handler = DefaultRequestHandler(
    agent_executor=SarExecutor(), task_store=InMemoryTaskStore(), agent_card=AGENT_CARD
)
app = Starlette(
    routes=create_agent_card_routes(AGENT_CARD)
    + create_jsonrpc_routes(handler, rpc_url="/")
    + [Route("/audit/{case_id}", audit), Route("/export/{case_id}", export)],
    middleware=[
        Middleware(
            CORSMiddleware,
            allow_origin_regex=r"^http://localhost:\d+$",
            allow_methods=["*"],
            allow_headers=["*"],
        )
    ],
)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(app, host=os.environ.get("HOST", "localhost"), port=PORT)
