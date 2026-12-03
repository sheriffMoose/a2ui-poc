"""One A2A service: agent card with the A2UI extension, JSON-RPC routes and REST routes on a
FastAPI app, served by uvicorn (one process per service).

`handler(text, action, capabilities)` is async and returns A2UI messages (sent as one A2UI
DataPart after validation against the catalogs active for the renderer), a str (sent as text), or
an async iterator of message lists (sent as a task, one artifact per list as soon as it is ready).
"""

import inspect
import logging
import os
from collections.abc import AsyncIterator, Awaitable, Callable

import uvicorn
from a2a.helpers.proto_helpers import new_message, new_task
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, Part, TaskState
from a2ui.a2a import (
    A2UI_MIME_TYPE,
    get_a2ui_agent_extension,
    renderer_capabilities_from_message,
    try_activate_a2ui_extension,
)
from a2ui.core import A2uiCatalogError
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.core.schema import ProtocolVersion
from a2ui.processor.catalog_config import CatalogConfig
from a2ui.utils.catalog_resolver import resolve_catalogs
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.common.a2ui import a2ui_part, messages_from, validate

logger = logging.getLogger(__name__)
BASIC = BasicCatalog()
Handler = Callable[
    [str | None, dict | None, dict], Awaitable[list[dict] | str | AsyncIterator[list[dict]]]
]


def card(
    name: str, url: str, skills: list[AgentSkill], catalogs, streaming: bool = False
) -> AgentCard:
    return AgentCard(
        name=name,
        description=f"AML {name} agent (SYNTHETIC DATA – POC)",
        version="0.1.0",
        supported_interfaces=[
            AgentInterface(url=url, protocol_binding="JSONRPC", protocol_version="1.0")
        ],
        capabilities=AgentCapabilities(
            streaming=streaming,
            extensions=[
                get_a2ui_agent_extension(
                    ProtocolVersion.V1_0, supported_catalog_ids=[c.catalog_id for c in catalogs]
                )
            ],
        ),
        default_input_modes=["text/plain", A2UI_MIME_TYPE],
        default_output_modes=["text/plain", A2UI_MIME_TYPE],
        skills=skills,
    )


class Executor(AgentExecutor):
    def __init__(self, card: AgentCard, catalogs, handler: Handler):
        self.card, self.catalogs, self.handler = card, catalogs, handler

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        async def reply(parts: list[Part]):
            await event_queue.enqueue_event(
                new_message(parts, context_id=context.context_id, task_id=context.task_id)
            )

        version = try_activate_a2ui_extension(context, self.card)
        capabilities = renderer_capabilities_from_message(context.message)
        # No renderer capabilities on this turn means no A2UI in the reply (extension spec).
        if version is None or capabilities is None:
            return await reply([Part(text="This agent needs an A2UI v1.0 renderer.")])
        try:
            catalogs = resolve_catalogs([CatalogConfig(c) for c in self.catalogs], capabilities)
        except A2uiCatalogError:
            return await reply([Part(text="No catalog in common with this renderer.")])
        messages = messages_from(context.message.parts)
        for m in messages:
            if "error" in m:
                logger.warning("Renderer error: %s", m["error"])
        action = next((m["action"] for m in messages if isinstance(m.get("action"), dict)), None)
        text = context.get_user_input().strip() or None
        if text is None and action is None:
            return await reply([Part(text="Say `open CASE-001`.")])
        out = await self.handler(text, action, capabilities)
        if isinstance(out, str):
            return await reply([Part(text=out)])
        if inspect.isasyncgen(out):
            task = new_task(context.task_id, context.context_id, TaskState.TASK_STATE_WORKING)
            await event_queue.enqueue_event(task)
            updater = TaskUpdater(event_queue, context.task_id, context.context_id)
            async for chunk in out:
                await updater.add_artifact([a2ui_part(validate(chunk, catalogs))])
            return await updater.complete()
        await reply([a2ui_part(validate(out, catalogs))])

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError


def create_app(
    *,
    card: AgentCard,
    request_handler,
    rest_router: APIRouter | None = None,
    title: str,
    cors: bool = True,
) -> FastAPI:
    app = FastAPI(title=title)
    # a2a-sdk builds plain Starlette routes; appended as-is, the card and JSON-RPC paths are unchanged.
    app.router.routes.extend(
        create_agent_card_routes(card) + create_jsonrpc_routes(request_handler, rpc_url="/")
    )
    if rest_router:
        app.include_router(rest_router)
    if cors:  # off for sub-apps mounted in main.py: the top-level app sets CORS once
        add_cors(app)
    return app


def add_cors(app: FastAPI) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^http://localhost:\d+$",
        allow_methods=["*"],
        allow_headers=["*"],
    )


def run(app: FastAPI, default_port: int) -> None:
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(
        app,
        host=os.environ.get("HOST", "localhost"),
        port=int(os.environ.get("PORT", default_port)),
    )


def build(
    name: str,
    port: int,
    skills: list[AgentSkill],
    handler: Handler,
    *,
    catalogs=(BASIC,),
    router: APIRouter | None = None,
    streaming: bool = False,
    base_url: str | None = None,
    cors: bool = True,
) -> FastAPI:
    """`base_url` is the JSON-RPC URL on the card (default: `PUBLIC_URL`, else standalone
    `http://localhost:<port>/`). Compose sets `PUBLIC_URL` to the service's own hostname."""
    base_url = (
        base_url
        or os.environ.get("PUBLIC_URL")
        or f"http://localhost:{int(os.environ.get('PORT', port))}/"
    )
    agent_card = card(name, base_url, skills, catalogs, streaming)
    request_handler = DefaultRequestHandler(
        agent_executor=Executor(agent_card, catalogs, handler),
        task_store=InMemoryTaskStore(),
        agent_card=agent_card,
    )
    return create_app(
        card=agent_card, request_handler=request_handler, rest_router=router, title=name, cors=cors
    )


def serve(name: str, port: int, skills: list[AgentSkill], handler: Handler, **kw) -> None:
    run(build(name, port, skills, handler, **kw), port)
