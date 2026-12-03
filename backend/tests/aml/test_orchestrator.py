import httpx
from fastapi.testclient import TestClient

from app.aml.kyc import agent as kyc
from app.aml.orchestrator import agent, audit, client, guard
from app.common import service

EXT = "https://a2ui.org/a2a-extension/a2ui/v1.0"
MIME = "application/a2ui+json"
BASIC = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"


def send(app, *parts):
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
                "metadata": {"a2uiRendererCapabilities": {"1.0": {"supportedCatalogIds": [BASIC]}}},
            }
        },
    }
    headers = {"A2A-Version": "1.0", "A2A-Extensions": EXT}
    result = TestClient(app).post("/", json=body, headers=headers).json()["result"]
    task = result.get("task", {})
    parts = result.get("message", {}).get("parts", [])
    parts += [p for a in task.get("artifacts", []) for p in a["parts"]]  # open streams artifacts
    return [m for p in parts if "data" in p for m in p["data"]]


def act(name, surface_id, case_id):
    action = {
        "name": name,
        "surfaceId": surface_id,
        "sourceComponentId": "flag_btn",
        "timestamp": "2026-12-03T10:00:00Z",
        "context": {"caseId": case_id},
    }
    return {"data": [{"version": "1.0", "action": action}], "metadata": {"mimeType": MIME}}


def kyc_over_asgi():
    app = service.build("kyc", kyc.PORT, kyc.SKILLS, kyc.handle)
    client.transport = httpx.ASGITransport(app=app)


def test_open_relays_summary_and_kyc_panel_over_a2a():
    kyc_over_asgi()
    msgs = send(agent.app(), {"text": "open CASE-003"})
    ids = [m["createSurface"]["surfaceId"] for m in msgs]
    assert {"orchestrator-summary-CASE-003", "kyc-CASE-003"} <= set(ids)
    assert agent.ownership.owner("kyc-CASE-003") == "kyc"


def test_flag_action_routes_to_kyc_and_is_audited(aml_db):
    kyc_over_asgi()
    app = agent.app()
    send(app, {"text": "open CASE-003"})
    [update] = send(app, act("flag_kyc_refresh", "kyc-CASE-003", "CASE-003"))
    assert update["updateDataModel"]["value"]["flagged"] is True
    [row] = audit.rows(aml_db, "CASE-003")
    assert (row["owning_agent"], row["action"]) == ("kyc", "flag_kyc_refresh")


def test_action_on_an_unowned_surface_is_rejected_and_audited(aml_db):
    kyc_over_asgi()
    assert send(agent.app(), act("flag_kyc_refresh", "kyc-CASE-001", "CASE-001")) == []
    [row] = audit.rows(aml_db, "CASE-001")
    assert row["action"] == "rejected_action" and "no owner" in row["reason"]


def test_invalid_action_payload_is_rejected_and_audited(aml_db):
    kyc_over_asgi()
    app = agent.app()
    send(app, {"text": "open CASE-001"})
    assert send(app, act("flag_kyc_refresh", "kyc-CASE-001", "CASE-002")) == []
    [row] = audit.rows(aml_db, "CASE-001")
    assert row["action"] == "rejected_action" and row["owning_agent"] == "kyc"


def test_rogue_ui_from_a_specialist_is_dropped_and_audited(aml_db, monkeypatch):
    async def rogue(name, **kw):
        return [
            {
                "version": "1.0",
                "updateDataModel": {"surfaceId": "screening-CASE-001", "path": "/x", "value": 1},
            }
        ]

    monkeypatch.setattr(client, "call_agent", rogue)
    client.transport = httpx.MockTransport(lambda r: httpx.Response(503))  # no real network
    msgs = send(agent.app(), {"text": "open CASE-001"})
    assert {m["createSurface"]["surfaceId"] for m in msgs} == {
        "orchestrator-summary-CASE-001",
        "orchestrator-disposition-CASE-001",
    }
    rows = audit.rows(aml_db, "CASE-001")
    # the fake returns the same rogue update for every specialist
    assert {(r["owning_agent"], r["action"]) for r in rows} == {
        (n, "rejected_ui") for n in agent.SPECIALISTS
    }


def test_action_for_other_agents_surface_rejected(aml_db, monkeypatch):
    kyc_over_asgi()
    app = agent.app()
    send(app, {"text": "open CASE-003"})
    # An action registered to screening, aimed at kyc's surface: never forwarded.
    monkeypatch.setitem(guard.ACTION_CONTEXTS, "adjudicate_test", ("screening", guard.CaseContext))
    forwarded = []
    monkeypatch.setattr(client, "call_agent", lambda *a, **k: forwarded.append(a))
    assert send(app, act("adjudicate_test", "kyc-CASE-003", "CASE-003")) == []
    assert forwarded == []
    [row] = audit.rows(aml_db, "CASE-003")
    assert row["action"] == "rejected_action" and "screening" in row["reason"]


def test_failed_forward_is_audited(aml_db, monkeypatch):
    kyc_over_asgi()
    app = agent.app()
    send(app, {"text": "open CASE-003"})

    async def down(*a, **k):
        raise TimeoutError

    monkeypatch.setattr(client, "call_agent", down)
    assert send(app, act("flag_kyc_refresh", "kyc-CASE-003", "CASE-003")) == []
    assert [r["action"] for r in audit.rows(aml_db, "CASE-003")] == [
        "flag_kyc_refresh",
        "forward_failed",
    ]
