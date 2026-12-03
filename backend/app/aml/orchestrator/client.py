"""Calls specialist agents over A2A, only at the allowlisted agent-card URLs."""

import asyncio
import json
import os
from urllib.parse import urlsplit

import httpx
from a2a.client import ClientCallContext, ClientConfig, ClientFactory
from a2a.client.card_resolver import parse_agent_card
from a2a.client.service_parameters import ServiceParametersFactory, with_a2a_extensions
from a2a.helpers.proto_helpers import new_message
from a2a.types import Part, Role, SendMessageRequest
from a2ui.a2a import get_a2ui_extension_uri
from a2ui.core.schema import ProtocolVersion

from app.common.a2ui import a2ui_part, messages_from

ALLOWLIST: dict[str, str] = json.loads(os.environ.get("AGENT_CARDS") or "{}") or {
    "kyc": "http://localhost:10102/.well-known/agent-card.json",
    "adverse_media": "http://localhost:10103/.well-known/agent-card.json",
    "screening": "http://localhost:10101/.well-known/agent-card.json",
}
EXTENSION = get_a2ui_extension_uri(ProtocolVersion.V1_0)
transport: httpx.AsyncBaseTransport | None = None  # tests swap in an ASGI or mock transport


class NotAllowed(Exception):
    """An agent name, card or interface URL that is not on the allowlist."""


def origin(url: str) -> tuple:
    u = urlsplit(url)
    return u.scheme, u.hostname, u.port or {"http": 80, "https": 443}.get(u.scheme)


async def call_parts(
    name: str, *, text=None, action=None, capabilities: dict, timeout: float
) -> list[Part]:
    """All parts of the agent's reply; TimeoutError past `timeout` seconds."""
    return await asyncio.wait_for(_call(name, text, action, capabilities), timeout)


async def call_agent(
    name: str, *, text=None, action=None, capabilities: dict, timeout: float
) -> list[dict]:
    """The A2UI messages of the agent's reply (text parts are ignored)."""
    parts = await call_parts(
        name, text=text, action=action, capabilities=capabilities, timeout=timeout
    )
    return messages_from(parts)


async def _call(name, text, action, capabilities) -> list[Part]:
    if name not in ALLOWLIST:
        raise NotAllowed(f"{name} is not on the allowlist")
    card_url = ALLOWLIST[name]
    async with httpx.AsyncClient(transport=transport, follow_redirects=False) as http:
        response = await http.get(card_url)
        if response.is_redirect:
            raise NotAllowed(f"{name}: the agent card redirects")
        response.raise_for_status()
        card = parse_agent_card(response.json())
        # A card could point the traffic elsewhere: every interface must sit on the card's origin.
        urls = [i.url for i in card.supported_interfaces]
        if not urls or any(origin(u) != origin(card_url) for u in urls):
            raise NotAllowed(f"{name}: interface URLs {urls} are off the allowlisted origin")
        client = ClientFactory(ClientConfig(streaming=False, httpx_client=http)).create(card)
        parts = [Part(text=text)] if text else []
        if action:
            parts.append(a2ui_part([{"version": "1.0", "action": action}]))
        message = new_message(parts, role=Role.ROLE_USER)
        message.extensions.append(EXTENSION)
        message.metadata.update({"a2uiRendererCapabilities": capabilities})
        context = ClientCallContext(
            service_parameters=ServiceParametersFactory.create([with_a2a_extensions([EXTENSION])])
        )
        out: list[Part] = []
        async for r in client.send_message(SendMessageRequest(message=message), context=context):
            if r.HasField("message"):
                out += r.message.parts
            elif r.HasField("task"):
                out += [p for a in r.task.artifacts for p in a.parts]
                out += r.task.status.message.parts
            elif r.HasField("artifact_update"):
                out += r.artifact_update.artifact.parts
        return out
