import asyncio

import pytest
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.utils import validate_payload
from fastapi.testclient import TestClient
from test_media import act, agents_up, ids, send

from app.aml.orchestrator import agent, audit, disposition, guard

ESCALATE, CLOSE, INFO = "escalate_to_sar", "close_no_concern", "request_more_info"


def surface_of(msgs, case_id):
    sid = disposition.surface_id(case_id)
    return next(
        m["createSurface"] for m in msgs if m.get("createSurface", {}).get("surfaceId") == sid
    )


def submit(app, case_id, decision, reason="Reviewed all panels", surface_id=None):
    context = {"caseId": case_id, "decision": decision, "reason": reason}
    return send(app, act("disposition", surface_id or disposition.surface_id(case_id), context))


def adjudicate(app, case_id, hit_id, decision, reason="Checked"):
    context = {"caseId": case_id, "hitId": hit_id, "decision": decision, "reason": reason}
    return send(app, act("adjudicate_hit", f"screening-{case_id}", context))


def paths(reply):
    return [m["updateDataModel"]["path"] for m in reply]


def actions(aml_db, case_id):
    return [(r["action"], r["reason"]) for r in audit.rows(aml_db, case_id)]


@pytest.mark.parametrize(
    "status, clear, info",
    [
        (None, False, False),  # screening unavailable: fail closed
        ({"unadjudicated": 1, "needs_info": 0}, False, False),
        ({"unadjudicated": 0, "needs_info": 1}, False, True),
        ({"unadjudicated": 0, "needs_info": 0}, True, True),
        ({"unadjudicated": "0", "needs_info": 0}, False, False),  # malformed reply
    ],
)
def test_gate(status, clear, info):
    g = disposition.gate(status)
    assert (g["clearOk"], g["infoOk"]) == (clear, info)
    assert disposition.allowed(INFO, g) is info
    assert disposition.allowed(ESCALATE, g) is clear and disposition.allowed(CLOSE, g) is clear


def test_open_renders_a_valid_gated_disposition_surface():
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    s = surface_of(send(app, {"text": "open CASE-001"}), "CASE-001")
    validate_payload([BasicCatalog()], [{"version": "1.0", "createSurface": s}])
    assert agent.ownership.owner(disposition.surface_id("CASE-001")) == "orchestrator"
    assert s["dataModel"]["gate"]["clearOk"] is False and s["dataModel"]["open"] is True
    buttons = [c for c in s["components"] if c["component"] == "Button"]
    assert [b["action"]["event"]["context"]["decision"] for b in buttons] == [ESCALATE, CLOSE, INFO]
    gates = [[r["condition"].get("@path") for r in b["@checks"]] for b in buttons]
    # required(reason), not(regex(reason, HTML_TAG)), then the gate flag
    assert [g[2] for g in gates] == ["/gate/clearOk", "/gate/clearOk", "/gate/infoOk"]


def test_case_1_close_is_blocked_until_the_hit_is_adjudicated(aml_db):
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    send(app, {"text": "open CASE-001"})
    # Forged (the button is disabled in the UI): refused, the reply only refreshes the gate.
    assert paths(submit(app, "CASE-001", CLOSE)) == ["/gate"]
    assert actions(aml_db, "CASE-001")[-1][0] == "disposition_blocked"

    reply = adjudicate(app, "CASE-001", "C-001:WL-001", "false_match", "Different DOB")
    [gate] = [m for m in reply if m["updateDataModel"]["surfaceId"].startswith("orchestrator-")]
    assert (
        gate["updateDataModel"]["path"] == "/gate" and gate["updateDataModel"]["value"]["clearOk"]
    )

    done = submit(app, "CASE-001", CLOSE, "Common name, **different DOB**")
    assert paths(done) == ["/gate", "/open", "/final"]
    assert disposition.get("CASE-001")["decision"] == CLOSE
    assert actions(aml_db, "CASE-001")[-1] == ("disposition", "Common name, **different DOB**")

    # One disposition per case: refused, the reply shows the stored decision.
    assert paths(submit(app, "CASE-001", ESCALATE)) == ["/gate", "/open", "/final"]
    assert actions(aml_db, "CASE-001")[-1] == ("disposition_blocked", "CASE-001 is already decided")
    assert [a for a, _ in actions(aml_db, "CASE-001")].count("disposition") == 1
    assert disposition.get("CASE-001")["decision"] == CLOSE

    exported = [r["action"] for r in TestClient(app).get("/audit/CASE-001").json()]
    assert {"disposition", "disposition_blocked", "adjudicate_hit"} <= set(exported)

    # A reopened case shows the decision read-only.
    agent.ownership.owners.clear()
    s = surface_of(send(app, {"text": "open CASE-001"}), "CASE-001")
    assert s["dataModel"]["open"] is False
    assert s["dataModel"]["final"]["label"] == "Close – no concern"


def test_case_2_true_match_allows_escalation(aml_db):
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    send(app, {"text": "open CASE-002"})
    adjudicate(app, "CASE-002", "CP-201:WL-002", "true_match", "Same registry number")
    assert submit(app, "CASE-002", ESCALATE) != []
    assert disposition.get("CASE-002")["decision"] == ESCALATE


def test_needs_info_allows_only_request_more_info(aml_db):
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    send(app, {"text": "open CASE-001"})
    adjudicate(app, "CASE-001", "C-001:WL-001", "needs_info", "Ask for passport")
    assert paths(submit(app, "CASE-001", ESCALATE)) == ["/gate"]
    assert "/final" in paths(submit(app, "CASE-001", INFO))
    assert [a for a, _ in actions(aml_db, "CASE-001")][-2:] == [
        "disposition_blocked",
        "disposition",
    ]


def test_case_3_request_more_info_is_allowed_at_once(aml_db):
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    s = surface_of(send(app, {"text": "open CASE-003"}), "CASE-003")
    assert s["dataModel"]["gate"]["infoOk"] is True
    assert submit(app, "CASE-003", INFO, "KYC turnover far above profile") != []
    row = disposition.get("CASE-003")
    assert (row["decision"], row["reason"], row["user"]) == (
        INFO,
        "KYC turnover far above profile",
        audit.DEMO_USER,
    )


def test_screening_down_blocks_disposition(aml_db):
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    send(app, {"text": "open CASE-003"})
    agents_up("kyc", "adverse_media")
    [gate] = submit(app, "CASE-003", INFO)
    assert gate["updateDataModel"]["value"]["infoOk"] is False
    assert actions(aml_db, "CASE-003")[-1][0] == "disposition_blocked"
    assert disposition.get("CASE-003") is None


@pytest.mark.parametrize(
    "decision, reason",
    [
        (CLOSE, "  "),
        (CLOSE, "<b>fine</b>"),
        (CLOSE, "ok</p>"),
        (CLOSE, "<img src=x>"),
        ("approve", "x"),
    ],  # reason required, no HTML tags
)
def test_bad_disposition_payloads_are_rejected(aml_db, decision, reason):
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    send(app, {"text": "open CASE-003"})
    assert submit(app, "CASE-003", decision, reason) == []
    assert actions(aml_db, "CASE-003")[-1][0] == "rejected_action"
    assert disposition.get("CASE-003") is None


def test_disposition_from_a_specialist_surface_is_rejected(aml_db):
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    assert "kyc-CASE-003" in ids(send(app, {"text": "open CASE-003"}))
    assert submit(app, "CASE-003", INFO, surface_id="kyc-CASE-003") == []
    assert actions(aml_db, "CASE-003")[-1][0] == "rejected_action"


def test_a_plain_less_than_is_fine(aml_db):
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    send(app, {"text": "open CASE-003"})
    assert "/final" in paths(submit(app, "CASE-003", INFO, "amount < 10k, ask for invoices"))
    assert disposition.get("CASE-003")["reason"] == "amount < 10k, ask for invoices"


def test_the_ui_blocks_tag_like_reasons_with_the_server_rule():
    s = disposition.surface("CASE-003", disposition.gate(None), None)["createSurface"]
    for b in (c for c in s["components"] if c["component"] == "Button"):
        [tags] = [r for r in b["@checks"] if r["condition"].get("@call") == "not"]
        regex = tags["condition"]["args"]["value"]
        assert regex["args"] == {"value": {"@path": "/reason"}, "pattern": guard.HTML_TAG}


def test_a_concurrent_double_submit_stores_and_audits_one_disposition(aml_db):
    agents_up("kyc", "screening", "adverse_media")
    send(agent.app(), {"text": "open CASE-003"})

    def action(decision):
        return {
            "name": "disposition",
            "surfaceId": disposition.surface_id("CASE-003"),
            "sourceComponentId": decision,
            "timestamp": "2026-12-03T10:00:00Z",
            "context": {"caseId": "CASE-003", "decision": decision, "reason": "Twice"},
        }

    async def both():
        caps = {"1.0": {"supportedCatalogIds": [BasicCatalog().catalog_id]}}
        return await asyncio.gather(
            agent.route(action(INFO), caps), agent.route(action(CLOSE), caps)
        )

    replies = asyncio.run(both())  # both pass the gate, then race to the insert
    assert all("/final" in paths(r) for r in replies)
    rows = [a for a, _ in actions(aml_db, "CASE-003")]
    assert sorted(rows) == ["disposition", "disposition_blocked"]
    assert actions(aml_db, "CASE-003")[-1] == ("disposition_blocked", "CASE-003 is already decided")
