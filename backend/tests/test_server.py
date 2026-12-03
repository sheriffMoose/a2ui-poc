from starlette.testclient import TestClient

from sar import server, ui

EXT = "https://a2ui.org/a2a-extension/a2ui/v1.0"
MIME = "application/a2ui+json"


def send(client, *parts):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "SendMessage",
        "params": {
            "message": {
                "messageId": "m1",
                "role": "ROLE_USER",
                "parts": list(parts),
                "extensions": [EXT],
                "metadata": {
                    "a2uiRendererCapabilities": {"1.0": {"supportedCatalogIds": [ui.CATALOG_ID]}}
                },
            }
        },
    }
    headers = {"A2A-Version": "1.0", "A2A-Extensions": EXT}
    result = client.post("/", json=body, headers=headers).json()["result"]
    message = result.get("message") or result["task"]["status"]["message"]
    return [m for p in message["parts"] if "data" in p for m in p["data"]]


def test_open_then_approve_over_a2a():
    client = TestClient(server.app)
    opened = send(client, {"text": "open CASE-001"})
    assert opened[0]["createSurface"]["dataModel"]["sections"][0]["key"] == "who"
    action = {
        "name": "approve",
        "surfaceId": "sar-CASE-001",
        "sourceComponentId": "approve_btn",
        "timestamp": "2026-12-03T10:00:00Z",
        "context": {"caseId": "CASE-001", "sectionKey": "who"},
    }
    updates = send(
        client, {"data": [{"version": "1.0", "action": action}], "metadata": {"mimeType": MIME}}
    )
    assert {u["updateDataModel"]["path"] for u in updates} == {
        "/sections/0",
        "/progress",
        "/audit/7",  # after the 7 draft rows written on open
    }
