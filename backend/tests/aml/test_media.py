import asyncio
import json
import time

import httpx
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.utils import validate_payload
from fastapi.testclient import TestClient

from app.aml.adverse_media import agent as media
from app.aml.adverse_media import tools
from app.aml.kyc import agent as kyc
from app.aml.orchestrator import agent, audit, client
from app.aml.screening import agent as screening
from app.common import llm, service

EXT = "https://a2ui.org/a2a-extension/a2ui/v1.0"
MIME = "application/a2ui+json"
BASIC = BasicCatalog().catalog_id
CAPS = {"1.0": {"supportedCatalogIds": [BASIC]}}


class Ports(httpx.AsyncBaseTransport):
    """localhost:<port> -> that agent's ASGI app; any other port refuses the connection."""

    def __init__(self, apps: dict):
        self.apps = {port: httpx.ASGITransport(app=a) for port, a in apps.items()}

    async def handle_async_request(self, request):
        if (t := self.apps.get(request.url.port)) is None:
            raise httpx.ConnectError("connection refused", request=request)
        return await t.handle_async_request(request)


def agents_up(*names):
    apps = {
        "kyc": (kyc.PORT, lambda: service.build("kyc", kyc.PORT, kyc.SKILLS, kyc.handle)),
        "adverse_media": (
            media.PORT,
            lambda: service.build("adverse_media", media.PORT, media.SKILLS, media.handle),
        ),
        "screening": (
            screening.PORT,
            lambda: service.build("screening", screening.PORT, screening.SKILLS, screening.handle),
        ),
    }
    client.transport = Ports({apps[n][0]: apps[n][1]() for n in names})


def body(method, *parts, caps=CAPS):
    message = {
        "messageId": "m1",
        "role": "ROLE_USER",
        "parts": list(parts),
        "extensions": [EXT],
        "metadata": {"a2uiRendererCapabilities": caps},
    }
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": {"message": message}}


HEADERS = {"A2A-Version": "1.0", "A2A-Extensions": EXT}


def send(app, *parts, caps=CAPS):
    result = TestClient(app).post("/", json=body("SendMessage", *parts, caps=caps), headers=HEADERS)
    result = result.json()["result"]
    if "message" in result:
        parts = result["message"]["parts"]
    else:
        task = result["task"]
        parts = [p for a in task.get("artifacts", []) for p in a["parts"]]
        parts += task["status"].get("message", {}).get("parts", [])
    return [m for p in parts if "data" in p for m in p["data"]]


def act(name, surface_id, context, source="btn"):
    action = {
        "name": name,
        "surfaceId": surface_id,
        "sourceComponentId": source,
        "timestamp": "2026-12-03T10:00:00Z",
        "context": context,
    }
    return {"data": [{"version": "1.0", "action": action}], "metadata": {"mimeType": MIME}}


def ids(msgs, kind="createSurface"):
    return [m[kind]["surfaceId"] for m in msgs if kind in m]


# --- search and relevance -------------------------------------------------------------------


def test_case_2_articles_match_the_counterparty_and_are_relevant():
    found = {a["article_id"]: a for a in tools.search("CASE-002")}
    assert set(found) == {"ART-001", "ART-002"}
    for a in found.values():
        assert a["match_score"] >= 85
        assert a["adverse_terms"]
        assert a["relevance"] >= 85
    assert found["ART-002"]["matched"] == ["Corvane Shipping Ltd", "Corvane Shipping Ltd"]


def test_case_3_hits_match_names_but_are_not_relevant():
    found = {a["article_id"]: a for a in tools.search("CASE-003")}
    assert set(found) == {"ART-003", "ART-004"}  # ART-005 matches nothing
    assert found["ART-004"]["matched"] == ["Sable Ridge", "Sable Ridge Consulting"]
    for a in found.values():
        assert a["match_score"] >= 85
        assert a["adverse_terms"] == []
        assert a["relevance"] < 50


def test_case_1_has_no_media():
    assert tools.search("CASE-001") == []


# --- panel and marks ------------------------------------------------------------------------


def test_open_builds_a_valid_media_surface():
    [msg] = asyncio.run(media.handle("open CASE-002", None, CAPS))
    validate_payload([BasicCatalog()], [msg])
    surface = msg["createSurface"]
    assert surface["surfaceId"] == "adverse_media-CASE-002"
    assert "Corvane" in surface["dataModel"]["summary"]
    assert set(surface["dataModel"]["marks"]) == {"ART-001", "ART-002"}


def test_mark_action_updates_the_panel_and_persists():
    action = {
        "name": "mark_article",
        "surfaceId": "adverse_media-CASE-003",
        "context": {"caseId": "CASE-003", "articleId": "ART-003", "relevant": False},
    }
    [msg] = asyncio.run(media.handle(None, action, CAPS))
    assert msg["updateDataModel"]["path"] == "/marks/ART-003"
    assert "not relevant" in msg["updateDataModel"]["value"]
    [reopened] = asyncio.run(media.handle("open CASE-003", None, CAPS))
    assert "not relevant" in reopened["createSurface"]["dataModel"]["marks"]["ART-003"]


def test_mark_for_an_article_outside_the_case_is_ignored():
    action = {
        "name": "mark_article",
        "surfaceId": "adverse_media-CASE-003",
        "context": {"caseId": "CASE-003", "articleId": "ART-001", "relevant": True},
    }
    assert asyncio.run(media.handle(None, action, CAPS)) == []


# --- fan-out, streaming, error cards, Retry -------------------------------------------------


def test_open_relays_all_panels_over_a2a():
    agents_up("kyc", "screening", "adverse_media")
    msgs = send(agent.app(), {"text": "open CASE-003"})
    assert set(ids(msgs)) == {
        "orchestrator-summary-CASE-003",
        "screening-CASE-003",
        "kyc-CASE-003",
        "adverse_media-CASE-003",
        "orchestrator-disposition-CASE-003",
    }
    assert agent.ownership.owner("adverse_media-CASE-003") == "adverse_media"


def test_agent_down_gives_an_error_card_quickly_and_the_others_render():
    agents_up("kyc", "screening")  # adverse_media's port refuses connections
    start = time.monotonic()
    msgs = send(agent.app(), {"text": "open CASE-003"})
    assert time.monotonic() - start < agent.TIMEOUT
    assert set(ids(msgs)) == {
        "orchestrator-summary-CASE-003",
        "screening-CASE-003",
        "kyc-CASE-003",
        "orchestrator-error-adverse_media-CASE-003",
        "orchestrator-disposition-CASE-003",
    }
    [card] = [m for m in msgs if "orchestrator-error" in json.dumps(m)]
    validate_payload([BasicCatalog()], [card])
    assert "Retry" in json.dumps(card)
    assert agent.ownership.owner("orchestrator-error-adverse_media-CASE-003") == "orchestrator"


def test_a_hanging_agent_times_out_and_streams_last(monkeypatch):
    real = client.call_agent

    async def call_agent(name, **kw):
        if name == "adverse_media":
            await asyncio.wait_for(asyncio.sleep(10), kw["timeout"])  # hangs past the timeout
        return await real(name, **kw)

    agents_up("kyc", "screening", "adverse_media")
    monkeypatch.setattr(client, "call_agent", call_agent)
    monkeypatch.setattr(agent, "TIMEOUT", 0.2)

    async def chunks():
        stream = await agent.handle("open CASE-003", None, CAPS)
        return [ids(c) async for c in stream]

    got = asyncio.run(chunks())
    # One chunk per panel (summary, disposition, specialists), as each completes.
    assert len(got) == 2 + len(agent.SPECIALISTS)
    assert got[-1] == ["orchestrator-error-adverse_media-CASE-003"]
    assert ["kyc-CASE-003"] in got


def test_open_streams_over_send_streaming_message():
    agents_up("kyc", "screening")
    with TestClient(agent.app()) as c:
        r = c.post(
            "/", json=body("SendStreamingMessage", {"text": "open CASE-003"}), headers=HEADERS
        )
    events = [json.loads(line[5:]) for line in r.text.splitlines() if line.startswith("data:")]
    updates = [e["result"]["artifactUpdate"] for e in events if "artifactUpdate" in e["result"]]
    assert len(updates) == 5  # summary, disposition, screening, kyc, error card: one event each


def error_card_up(app):
    agents_up("kyc", "screening")
    send(app, {"text": "open CASE-003"})
    eid = "orchestrator-error-adverse_media-CASE-003"
    return act("retry_agent", eid, {"caseId": "CASE-003", "agent": "adverse_media"}, "retry_btn")


def test_retry_success_deletes_the_error_card_and_renders_the_panel(aml_db):
    app = agent.app()
    retry = error_card_up(app)
    agents_up("kyc", "screening", "adverse_media")  # the agent is back
    msgs = send(app, retry)
    assert ids(msgs, "deleteSurface") == ["orchestrator-error-adverse_media-CASE-003"]
    assert ids(msgs) == ["adverse_media-CASE-003"]
    assert agent.ownership.owner("orchestrator-error-adverse_media-CASE-003") is None
    [row] = audit.rows(aml_db, "CASE-003")
    assert (row["owning_agent"], row["action"]) == ("orchestrator", "retry_agent")


def test_retry_while_still_down_keeps_one_error_card():
    app = agent.app()
    retry = error_card_up(app)
    msgs = send(app, retry)
    assert ids(msgs) == [] and ids(msgs, "deleteSurface") == []
    assert ids(msgs, "updateDataModel") == ["orchestrator-error-adverse_media-CASE-003"]


def test_retry_naming_another_agent_than_its_card_is_rejected(aml_db):
    app = agent.app()
    error_card_up(app)
    eid = "orchestrator-error-adverse_media-CASE-003"
    forged = act("retry_agent", eid, {"caseId": "CASE-003", "agent": "kyc"}, "retry_btn")
    assert send(app, forged) == []
    [row] = audit.rows(aml_db, "CASE-003")
    assert row["action"] == "rejected_action"


def test_mark_routes_to_adverse_media_and_is_audited(aml_db):
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    send(app, {"text": "open CASE-002"})
    ctx = {"caseId": "CASE-002", "articleId": "ART-001", "relevant": True}
    [update] = send(app, act("mark_article", "adverse_media-CASE-002", ctx))
    assert update["updateDataModel"]["path"] == "/marks/ART-001"
    [row] = audit.rows(aml_db, "CASE-002")
    assert (row["owning_agent"], row["action"]) == ("adverse_media", "mark_article")


def test_an_action_sent_to_a_surface_of_another_owner_is_rejected(aml_db):
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    send(app, {"text": "open CASE-002"})
    ctx = {"caseId": "CASE-002", "articleId": "ART-001", "relevant": True}
    assert send(app, act("mark_article", "kyc-CASE-002", ctx)) == []
    [row] = audit.rows(aml_db, "CASE-002")
    assert row["action"] == "rejected_action" and "belongs to" in row["reason"]


def test_reopening_always_creates_the_error_card_for_a_fresh_page():
    app = agent.app()
    error_card_up(app)  # a first page saw the card
    msgs = send(app, {"text": "open CASE-003"})  # a new page has no surfaces yet
    assert "orchestrator-error-adverse_media-CASE-003" in ids(msgs)
    assert ids(msgs, "updateDataModel") == []


def test_reopening_once_the_agent_is_back_sends_no_delete_for_a_card_the_page_never_had():
    app = agent.app()
    error_card_up(app)
    agents_up("kyc", "screening", "adverse_media")
    msgs = send(app, {"text": "open CASE-003"})
    assert ids(msgs, "deleteSurface") == [] and "adverse_media-CASE-003" in ids(msgs)


def test_screening_down_gets_its_own_error_card():
    agents_up("kyc", "adverse_media")
    msgs = send(agent.app(), {"text": "open CASE-002"})
    assert "orchestrator-error-screening-CASE-002" in ids(msgs)
    assert {"kyc-CASE-002", "adverse_media-CASE-002"} <= set(ids(msgs))
    assert agent.ownership.owner("orchestrator-error-screening-CASE-002") == "orchestrator"


# --- live-mode guards and concurrency -------------------------------------------------------


def test_a_failing_case_summary_does_not_sink_the_stream(monkeypatch):
    def boom(prompt_key, context):
        raise RuntimeError("LLM down")

    agents_up("kyc", "screening", "adverse_media")
    monkeypatch.setattr(llm, "write", lambda k, c: boom(k, c) if k == "case_summary" else "ok")
    msgs = send(agent.app(), {"text": "open CASE-003"})
    assert {"orchestrator-summary-CASE-003", "kyc-CASE-003", "adverse_media-CASE-003"} <= set(
        ids(msgs)
    )
    assert agent.SUMMARY_FALLBACK in json.dumps(msgs)


def test_a_hanging_media_summary_falls_back_within_its_budget(monkeypatch):
    monkeypatch.setattr(llm, "write", lambda k, c: time.sleep(2) or "late")
    monkeypatch.setattr(media, "SUMMARY_TIMEOUT_S", 0.1)

    async def timed():  # asyncio.run then waits for the sleeping thread, so time inside it
        start = time.monotonic()
        return await media.handle("open CASE-002", None, CAPS), time.monotonic() - start

    [panel], elapsed = asyncio.run(timed())
    assert elapsed < 1
    assert panel["createSurface"]["dataModel"]["summary"] == media.FALLBACK


def test_concurrent_opens_of_different_cases_all_succeed():
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()

    async def open_all():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as c:
            cases = ["CASE-001", "CASE-002", "CASE-003"]
            replies = await asyncio.gather(
                *(
                    c.post("/", json=body("SendMessage", {"text": f"open {x}"}), headers=HEADERS)
                    for x in cases
                )
            )
        return cases, replies

    cases, replies = asyncio.run(open_all())
    for case_id, r in zip(cases, replies):
        task = r.json()["result"]["task"]
        assert task["status"]["state"] == "TASK_STATE_COMPLETED"
        msgs = [m for a in task["artifacts"] for p in a["parts"] for m in p["data"]]
        assert {f"orchestrator-summary-{case_id}", f"kyc-{case_id}"} <= set(ids(msgs))
        assert not any("orchestrator-error" in s for s in ids(msgs))
