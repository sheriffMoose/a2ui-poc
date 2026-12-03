"""A2A server: answers `open CASE-xxx` with the case's A2UI v1.0 surface."""

import logging
import re

import uvicorn
from a2a.helpers.proto_helpers import new_data_part, new_message, new_text_message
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
from a2ui.core.schema import ProtocolVersion
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware

from sar import tools, ui

logger = logging.getLogger(__name__)
PORT = 10002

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


class SarExecutor(AgentExecutor):
    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        version = try_activate_a2ui_extension(context, AGENT_CARD)
        # No renderer capabilities on this turn means no A2UI in the reply (extension spec).
        if version is None or renderer_capabilities_from_message(context.message) is None:
            await event_queue.enqueue_event(
                new_text_message("This agent needs an A2UI v1.0 renderer.")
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
        msg = ui.create_surface(case, tools.summarize_activity(case_id), [])
        await event_queue.enqueue_event(
            new_message([a2ui_part([msg])], context_id=context.context_id, task_id=context.task_id)
        )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError


handler = DefaultRequestHandler(
    agent_executor=SarExecutor(), task_store=InMemoryTaskStore(), agent_card=AGENT_CARD
)
app = Starlette(
    routes=create_agent_card_routes(AGENT_CARD) + create_jsonrpc_routes(handler, rpc_url="/"),
    middleware=[
        Middleware(
            CORSMiddleware,
            allow_origins=["http://localhost:5173"],
            allow_methods=["*"],
            allow_headers=["*"],
        )
    ],
)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(app, host="localhost", port=PORT)
