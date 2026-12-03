import asyncio
import json
from urllib.parse import urlsplit

import httpx
import pytest
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.utils import validate_payload
from fastapi.testclient import TestClient

from app.aml.kyc import agent as kyc
from app.aml.orchestrator import agent, audit, client, guard
from app.aml.screening import agent as screening
from app.aml.screening import tools
from app.common import service

CAPS = {"1.0": {"supportedCatalogIds": [BasicCatalog().catalog_id]}}
EXT = "https://a2ui.org/a2a-extension/a2ui/v1.0"
MIME = "application/a2ui+json"


@pytest.mark.parametrize(
    "score, level", [(100, "hit"), (90, "hit"), (89.9, "possible"), (80, "possible"), (79.9, None)]
)
def test_thresholds(score, level):
    assert tools.level(score) == level


def test_case_1_common_name_is_a_hit_with_differing_dob_and_nationality():
    [hit] = tools.screen("CASE-001")
    assert hit["hit_id"] == "C-001:WL-001"
    assert (hit["party"]["name"], hit["entry"]["name"]) == ("John Smith", "Jon Smith")
    assert hit["score"] == pytest.approx(94.7, abs=0.1)
    assert hit["level"] == "hit"
    assert hit["differs"] == ["dob", "nationality"]


def test_case_2_counterparty_hit():
    [hit] = tools.screen("CASE-002")
    assert hit["hit_id"] == "CP-201:WL-002"
    assert hit["party"]["role"] == "Counterparty"
    assert (hit["party"]["name"], hit["entry"]["name"]) == (
        "Corvane Shipping Ltd",
        "Korvane Shipping Ltd",
    )
    assert hit["score"] == pytest.approx(95.0, abs=0.1)
    assert hit["differs"] == []


def test_case_3_has_no_hits():
    assert tools.screen("CASE-003") == []


def run(text=None, action=None):
    return asyncio.run(screening.handle(text, action, CAPS))


def test_open_builds_a_valid_side_by_side_panel():
    [msg] = run("open CASE-001")
    validate_payload([BasicCatalog()], [msg])
    surface = msg["createSurface"]
    assert surface["surfaceId"] == "screening-CASE-001"
    texts = [c.get("text") for c in surface["components"]]
    assert texts.count("differs") == 2
    buttons = [c for c in surface["components"] if c["component"] == "Button"]
    assert len(buttons) == 3
    event = buttons[0]["action"]["event"]
    assert event["context"]["reason"] == {"@path": "/hits/0/reason"}
    assert all(b["@checks"] for b in buttons)  # disabled until a reason is typed
    # Reason and buttons only while the hit is open; then the decision as a badge.
    by_id = {c["id"]: c for c in surface["components"]}
    gated = [
        c
        for c in surface["components"]
        if c.get("@metadata", {}).get("extensions", {}).get("showIf") == "/hits/0/open"
    ]
    assert len(gated) == 1 and {"TextField", "Row"} == {
        by_id[i]["component"] for i in gated[0]["children"]
    }
    [badge] = [c for c in surface["components"] if c.get("text") == {"@path": "/hits/0/decision"}]
    assert badge["@metadata"]["extensions"] == {"badge": True, "hideWhenEmpty": True}
    assert surface["dataModel"]["hits"][0] | {"hitId": None} == {
        "hitId": None,
        "reason": "",
        "open": True,
        "decision": "",
        "adjudication": "Not adjudicated yet",
    }


def test_open_case_without_hits_says_so():
    [msg] = run("open CASE-003")
    validate_payload([BasicCatalog()], [msg])
    assert msg["createSurface"]["dataModel"]["hits"] == []


def adjudicate(case_id, hit_id, decision="false_match", reason="Different DOB and nationality"):
    return {
        "name": "adjudicate_hit",
        "surfaceId": f"screening-{case_id}",
        "sourceComponentId": "false_0",
        "timestamp": "2026-12-03T10:00:00Z",
        "context": {"caseId": case_id, "hitId": hit_id, "decision": decision, "reason": reason},
    }


def test_adjudication_is_stored_and_status_counts_down():
    assert json.loads(run("status CASE-001")) == {
        "unadjudicated": 1,
        "needs_info": 0,
        "hit_names": [],
    }
    hit, status = run(action=adjudicate("CASE-001", "C-001:WL-001"))
    assert hit["updateDataModel"]["path"] == "/hits/0"
    value = hit["updateDataModel"]["value"]
    assert (value["open"], value["decision"]) == (False, "False match")
    assert value["adjudication"].startswith("Different DOB and nationality")
    assert status["updateDataModel"]["path"] == "/status"
    assert json.loads(run("status CASE-001")) == {
        "unadjudicated": 0,
        "needs_info": 0,
        "hit_names": [],
    }
    [reopened] = run("open CASE-001")
    assert reopened["createSurface"]["dataModel"]["hits"][0]["decision"] == "False match"


@pytest.mark.parametrize(
    "case_id, hit_id, decision, reason",
    [
        ("CASE-001", "C-001:WL-001", "false_match", "   "),  # reason required
        ("CASE-001", "C-001:WL-001", "maybe", "x"),  # unknown decision
        ("CASE-001", "CP-201:WL-002", "true_match", "x"),  # hit of another case
    ],
)
def test_bad_adjudications_are_refused(case_id, hit_id, decision, reason):
    assert run(action=adjudicate(case_id, hit_id, decision, reason)) == []
    assert json.loads(run("status CASE-001")) == {
        "unadjudicated": 1,
        "needs_info": 0,
        "hit_names": [],
    }


def test_guard_requires_a_reason():
    with pytest.raises(ValueError):
        guard.parse_action(adjudicate("CASE-002", "CP-201:WL-002", reason=" "))
    ok = guard.parse_action(adjudicate("CASE-002", "CP-201:WL-002", reason=" Owner match "))
    assert ok["context"]["reason"] == "Owner match"


class ByPort(httpx.AsyncBaseTransport):
    """Routes each request to the in-process app serving that port."""

    def __init__(self, apps):
        self.apps = {p: httpx.ASGITransport(app=a) for p, a in apps.items()}

    async def handle_async_request(self, request):
        return await self.apps[urlsplit(str(request.url)).port].handle_async_request(request)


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
                "metadata": {"a2uiRendererCapabilities": CAPS},
            }
        },
    }
    headers = {"A2A-Version": "1.0", "A2A-Extensions": EXT}
    result = TestClient(app).post("/", json=body, headers=headers).json()["result"]
    task = result.get("task", {})
    parts = result.get("message", {}).get("parts", [])
    parts += [p for a in task.get("artifacts", []) for p in a["parts"]]  # open streams artifacts
    return [m for p in parts if "data" in p for m in p["data"]]


def test_adjudication_routes_to_screening_only_and_is_audited(aml_db, monkeypatch):
    client.transport = ByPort(
        {
            screening.PORT: service.build(
                "screening", screening.PORT, screening.SKILLS, screening.handle
            ),
            kyc.PORT: service.build("kyc", kyc.PORT, kyc.SKILLS, kyc.handle),
        }
    )
    app = agent.app()
    ids = [m["createSurface"]["surfaceId"] for m in send(app, {"text": "open CASE-002"})]
    assert "screening-CASE-002" in ids and "kyc-CASE-002" in ids

    called, original = [], client.call_agent

    async def spy(name, **kw):
        called.append(name)
        return await original(name, **kw)

    monkeypatch.setattr(client, "call_agent", spy)
    action = adjudicate("CASE-002", "CP-201:WL-002", "true_match", "Same registry number")
    reply = send(
        app, {"data": [{"version": "1.0", "action": action}], "metadata": {"mimeType": MIME}}
    )
    assert called == ["screening"]
    assert [m["updateDataModel"]["surfaceId"] for m in reply] == ["screening-CASE-002"] * 2 + [
        "orchestrator-disposition-CASE-002"  # the gate, refreshed after the adjudication
    ]
    [row] = audit.rows(aml_db, "CASE-002")
    assert (row["owning_agent"], row["action"]) == ("screening", "adjudicate_hit")
    assert row["payload"]["context"]["reason"] == "Same registry number"
    assert row["reason"] == "Same registry number"

    export = TestClient(app).get("/audit/CASE-002")
    assert export.status_code == 200 and "attachment" in export.headers["content-disposition"]
    assert export.json()[0]["action"] == "adjudicate_hit"
    assert TestClient(app).get("/audit/nope").status_code == 404


def test_status_counts_needs_info_separately():
    _hit, status = run(
        action=adjudicate("CASE-001", "C-001:WL-001", "needs_info", "Ask for passport")
    )
    assert json.loads(run("status CASE-001")) == {
        "unadjudicated": 0,
        "needs_info": 1,
        "hit_names": [],
    }
    assert status["updateDataModel"]["value"] == "0 of 1 hits unadjudicated, 1 needs info"


def test_readjudication_replaces_decision():
    run(action=adjudicate("CASE-001", "C-001:WL-001", "needs_info", "Ask for passport"))
    run(action=adjudicate("CASE-001", "C-001:WL-001", "true_match", "Passport matches"))
    assert json.loads(run("status CASE-001")) == {
        "unadjudicated": 0,
        "needs_info": 0,
        "hit_names": [],
    }


def test_empty_reply_to_a_forwarded_action_is_audited(aml_db, monkeypatch):
    client.transport = ByPort(
        {
            screening.PORT: service.build(
                "screening", screening.PORT, screening.SKILLS, screening.handle
            ),
            kyc.PORT: service.build("kyc", kyc.PORT, kyc.SKILLS, kyc.handle),
        }
    )
    app = agent.app()
    send(app, {"text": "open CASE-002"})
    monkeypatch.setattr(tools, "screen", lambda case_id: [])  # screening no longer knows the hit
    action = adjudicate("CASE-002", "CP-201:WL-002", "true_match", "Same registry number")
    part = {"data": [{"version": "1.0", "action": action}], "metadata": {"mimeType": MIME}}
    assert send(app, part) == []
    rows = audit.rows(aml_db, "CASE-002")
    assert [(r["owning_agent"], r["action"]) for r in rows] == [
        ("screening", "adjudicate_hit"),
        ("screening", "forward_refused"),
    ]
