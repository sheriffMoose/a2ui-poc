from fastapi.testclient import TestClient

from app.sar import actions, server, tools, ui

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
        "/sections/0/status",
        "/sections/0/statusIcon",
        "/sections/0/actionable",
        "/progress",
        "/audit/7",  # after the 7 draft rows written on open
    }


def test_audit_endpoint_returns_rows():
    client = TestClient(server.app)
    send(client, {"text": "open CASE-001"})
    rows = client.get("/audit/CASE-001").json()
    assert [r["action"] for r in rows] == ["draft"] * 7
    assert rows[0]["user"] == "demo.investigator"
    assert client.get("/audit/CASE-999").status_code == 404


def test_export_needs_assembled():
    client = TestClient(server.app)
    send(client, {"text": "open CASE-001"})
    assert client.get("/export/CASE-001?format=md").status_code == 409
    assert client.get("/export/CASE-999?format=md").status_code == 404
    from tests.sar.test_actions import approve_all, assemble

    approve_all(tools.db())
    assemble(tools.db())
    md = client.get("/export/CASE-001?format=md")
    assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown")
    assert md.text.count("\n## ") == 7
    js = client.get("/export/CASE-001?format=json")
    assert js.headers["content-type"] == "application/json"
    assert js.json()["case_id"] == "CASE-001"


def test_renderer_error_over_a2a_is_audited(caplog):
    client = TestClient(server.app)
    send(client, {"text": "open CASE-001"})
    error = {"code": "UNKNOWN_COMPONENT_TYPE", "message": "ScriptTag", "surfaceId": "sar-CASE-001"}
    updates = send(
        client, {"data": [{"version": "1.0", "error": error}], "metadata": {"mimeType": MIME}}
    )
    assert [u["updateDataModel"]["path"] for u in updates] == ["/audit/7"]
    assert "UNKNOWN_COMPONENT_TYPE" in caplog.text


def test_edit_after_assemble_clears_preview_and_blocks_export():
    from tests.sar.test_actions import act, approve_all, assemble

    client = TestClient(server.app)
    send(client, {"text": "open CASE-001"})
    conn = tools.db()
    approve_all(conn)
    assemble(conn)
    assert client.get("/export/CASE-001?format=md").status_code == 200
    # Regenerate is the only way back from approved; it invalidates the assembled SAR.
    msgs = actions.handle(conn, act(name="regenerate", section="why", instruction="again"))
    updates = {m["updateDataModel"]["path"]: m["updateDataModel"]["value"] for m in msgs}
    assert updates["/assembled"] == {
        "markdown": "",
        "body": "",
        "buttonLabel": "Generate SAR narrative",
        "buttonIcon": "star",
    }
    for fmt in ("md", "json"):
        res = client.get(f"/export/CASE-001?format={fmt}")
        assert res.status_code == 409 and "re-assemble" in res.json()["error"]
    reopened = send(client, {"text": "open CASE-001"})
    assert reopened[0]["createSurface"]["dataModel"]["assembled"] == {
        "markdown": "",
        "body": "",
        "buttonLabel": "Generate SAR narrative",
        "buttonIcon": "star",
    }


def test_reassemble_after_edit_exports_new_text():
    from tests.sar.test_actions import act, approve_all, assemble

    client = TestClient(server.app)
    send(client, {"text": "open CASE-001"})
    conn = tools.db()
    approve_all(conn)
    assemble(conn)
    actions.handle(conn, act(name="regenerate", section="why", instruction="again"))
    actions.handle(
        conn, act(name="approve_with_changes", section="why", text="Changed [KYC-S001].")
    )
    assemble(conn)
    md = client.get("/export/CASE-001?format=md")
    assert md.status_code == 200 and "Changed [KYC-S001]." in md.text


def test_concurrent_first_opens_all_succeed():
    from concurrent.futures import ThreadPoolExecutor

    def open_case(case_id):
        reply = send(TestClient(server.app), {"text": f"open {case_id}"})
        return reply[0]["createSurface"]["surfaceId"]

    def audit(case_id):
        return TestClient(server.app).get(f"/audit/{case_id}").status_code

    # Opens overlap each other and /audit reads of the same connection.
    with ThreadPoolExecutor(6) as pool:
        opens = pool.map(open_case, ["CASE-001", "CASE-002", "CASE-003"])
        audits = pool.map(audit, ["CASE-001", "CASE-002", "CASE-003"] * 3)
        assert list(opens) == ["sar-CASE-001", "sar-CASE-002", "sar-CASE-003"]
        assert set(audits) == {200}
