"""main.py: every agent mounted on one app; the orchestrator->specialist A2A hop stays in it."""

import httpx
import pytest
from fastapi.testclient import TestClient

import main
from app.aml.catalog.builder import AML_ID
from app.aml.orchestrator import agent, client
from app.common import db
from app.sar import store, tools

BASE = "http://testserver"
EXT = "https://a2ui.org/a2a-extension/a2ui/v1.0"
BASIC = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"
MIME = "application/a2ui+json"


@pytest.fixture(autouse=True)
def dbs(monkeypatch):
    monkeypatch.delenv("AGENT_CARDS", raising=False)
    monkeypatch.setattr(
        client, "ALLOWLIST", client.ALLOWLIST
    )  # create() replaces it; restore after
    db.conn = db.connect(":memory:")
    tools.conn = store.init_db(":memory:")
    agent.ownership.owners.clear()
    app = main.create(BASE)  # sets the single-mode allowlist; the A2A hop goes through `app` itself
    monkeypatch.setattr(client, "transport", httpx.ASGITransport(app=app))
    yield app
    db.conn = tools.conn = None


def send(http, url, text_or_part):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "SendMessage",
        "params": {
            "message": {
                "messageId": "m1",
                "role": "ROLE_USER",
                "parts": [
                    {"text": text_or_part} if isinstance(text_or_part, str) else text_or_part
                ],
                "extensions": [EXT],
                "metadata": {
                    "a2uiRendererCapabilities": {"1.0": {"supportedCatalogIds": [BASIC, AML_ID]}}
                },
            }
        },
    }
    headers = {"A2A-Version": "1.0", "A2A-Extensions": EXT}
    result = http.post(url, json=body, headers=headers).json()["result"]
    task = result.get("task", {})
    parts = result.get("message", {}).get("parts", [])
    parts += [p for a in task.get("artifacts", []) for p in a["parts"]]
    return [m for p in parts if "data" in p for m in p["data"]]


def test_single_mode_allowlist_points_at_the_mounted_specialists():
    assert main.cards("http://localhost:8000") == {
        n: f"http://localhost:8000/aml/{n}/.well-known/agent-card.json"
        for n in ["screening", "kyc", "adverse_media"]
    }


def test_create_sets_the_single_mode_allowlist_without_main():
    main.create("http://other:9000")
    assert client.ALLOWLIST == main.cards("http://other:9000")


def test_explicit_agent_cards_env_wins(monkeypatch):
    explicit = {"kyc": "http://kyc.internal/.well-known/agent-card.json"}
    monkeypatch.setenv("AGENT_CARDS", "set")
    monkeypatch.setattr(client, "ALLOWLIST", explicit)
    main.create(BASE)
    assert client.ALLOWLIST is explicit


def test_every_mounted_card_has_the_prefixed_interface_url(dbs):
    http = TestClient(dbs)
    assert http.get("/health").json()["agents"] == list(main.AGENTS)
    for prefix in main.AGENTS:
        card = http.get(f"{prefix}/.well-known/agent-card.json").json()
        assert [i["url"] for i in card["supportedInterfaces"]] == [f"{BASE}{prefix}/"]


def test_cors_header_is_sent_once(dbs):
    r = TestClient(dbs).get(
        "/aml/kyc/.well-known/agent-card.json", headers={"Origin": "http://localhost:5180"}
    )
    assert r.headers.get_list("access-control-allow-origin") == ["http://localhost:5180"]


def test_workspace_case_opens_end_to_end_through_the_single_app(dbs):
    http = TestClient(dbs)
    ids = {m["createSurface"]["surfaceId"] for m in send(http, "/aml/orchestrator/", "open CASE-002")
           if "createSurface" in m}  # fmt: skip
    assert {"kyc-CASE-002", "adverse_media-CASE-002", "screening-CASE-002"} <= ids
    assert "orchestrator-network-CASE-002" in ids
    assert not any(i.startswith("orchestrator-error-") for i in ids)
    assert http.get("/aml/orchestrator/audit/CASE-002").status_code == 200


def test_sar_case_opens_through_the_prefix(dbs):
    http = TestClient(dbs)
    [msg] = send(http, "/sar/", "open CASE-001")
    assert msg["createSurface"]["surfaceId"] == "sar-CASE-001"
    assert [r["action"] for r in http.get("/sar/audit/CASE-001").json()] == ["draft"] * 7
    assert http.get("/sar/export/CASE-001").status_code == 409  # not assembled yet


def test_disposition_through_the_single_app(dbs):
    http = TestClient(dbs)
    ids = {m["createSurface"]["surfaceId"] for m in send(http, "/aml/orchestrator/", "open CASE-003")
           if "createSurface" in m}  # fmt: skip
    assert "orchestrator-disposition-CASE-003" in ids
    action = {
        "name": "disposition",
        "surfaceId": "orchestrator-disposition-CASE-003",
        "sourceComponentId": "request_more_info",
        "timestamp": "2026-12-03T10:00:00Z",
        "context": {"caseId": "CASE-003", "decision": "request_more_info", "reason": "Ask for SoF"},
    }
    part = {"data": [{"version": "1.0", "action": action}], "metadata": {"mimeType": MIME}}
    reply = send(http, "/aml/orchestrator/", part)
    # The gate came from screening over A2A on this same server, then the decision was stored.
    assert [m["updateDataModel"]["path"] for m in reply] == ["/gate", "/open", "/final"]
    rows = http.get("/aml/orchestrator/audit/CASE-003").json()
    assert (rows[-1]["action"], rows[-1]["reason"]) == ("disposition", "Ask for SoF")
