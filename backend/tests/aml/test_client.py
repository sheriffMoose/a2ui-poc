import asyncio

import httpx
import pytest

from app.aml.orchestrator import client

CAPS = {
    "1.0": {
        "supportedCatalogIds": ["https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"]
    }
}
CARD_URL = client.ALLOWLIST["kyc"]


def call(name="kyc"):
    return asyncio.run(client.call_agent(name, text="open CASE-001", capabilities=CAPS, timeout=5))


def serve(handler):
    client.transport = httpx.MockTransport(handler)


def card(url):
    return {
        "name": "kyc", "description": "x", "version": "0.1.0",
        "supportedInterfaces": [{"url": url, "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}],
        "capabilities": {}, "defaultInputModes": [], "defaultOutputModes": [], "skills": [],
    }  # fmt: skip


def test_refuses_a_name_off_the_allowlist():
    with pytest.raises(client.NotAllowed):
        call("evil")


def test_refuses_a_card_whose_interface_has_another_origin():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, json=card("http://evil.example:80/"))

    serve(handler)
    with pytest.raises(client.NotAllowed):
        call()
    assert calls == [CARD_URL]  # nothing was sent to the other origin


def test_refuses_a_card_redirect():
    serve(lambda r: httpx.Response(302, headers={"location": "http://evil.example/card.json"}))
    with pytest.raises(client.NotAllowed):
        call()


def test_times_out():
    async def handler(request):
        await asyncio.sleep(1)
        return httpx.Response(200, json=card(CARD_URL))

    serve(handler)
    with pytest.raises(TimeoutError):
        asyncio.run(client.call_agent("kyc", text="x", capabilities=CAPS, timeout=0.05))
