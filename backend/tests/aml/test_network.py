import asyncio
import json

from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.utils import validate_payload
from test_media import act, agents_up, send

from app.aml.catalog import builder
from app.aml.orchestrator import agent, audit, guard, network
from app.aml.screening import agent as screening
from app.aml.screening import tools
from app.common.a2ui import invalid

AML = "https://a2ui-poc.local/catalogs/aml/v1/catalog.json"
BASIC = BasicCatalog().catalog_id
CAPS = {"1.0": {"supportedCatalogIds": [BASIC, AML]}}


def surface(case_id="CASE-002", hit_names=("Corvane Shipping Ltd",)):
    return network.surface(case_id, network.get_counterparties(case_id, list(hit_names)), True)


def component(msg, name="CounterpartyNetwork"):
    return next(c for c in msg["createSurface"]["components"] if c["component"] == name)


def test_catalog_json_loads_with_the_aml_id():
    assert builder.AML_CATALOG.catalog_id == AML
    assert set(builder.AML_CATALOG.to_json()["components"]) == {"CounterpartyNetwork"}


def test_network_surface_mixes_basic_and_aml_and_validates():
    msg = surface()
    assert msg["createSurface"]["surfaceId"] == "orchestrator-network-CASE-002"
    assert msg["createSurface"]["catalogId"] == BASIC  # surface default stays basic
    net = component(msg)
    assert net["@catalogId"] == AML
    assert net["nodes"] == {"@path": "/network/nodes"}
    assert net["edges"] == {"@path": "/network/edges"}
    assert net["onNodeClick"]["event"] == {
        "name": "open_counterparty",
        "context": {"caseId": "CASE-002"},
    }
    validate_payload([BasicCatalog(), builder.AML_CATALOG], [msg])


def test_a_basic_only_processor_rejects_the_component():
    assert "Catalog not found" in invalid(surface(), agent.SPECIALIST_CATALOGS)
    # A specialist that sends it anyway is dropped by the guard.
    rogue = json.loads(json.dumps(surface()).replace("orchestrator-network", "kyc-network"))
    accepted, [r] = agent.ownership.accept("kyc", [rogue], agent.SPECIALIST_CATALOGS)
    assert accepted == [] and "Catalog not found" in r["reason"]


def test_get_counterparties_puts_the_subject_at_the_center_and_sums_amounts():
    g = network.get_counterparties("CASE-002", ["Corvane Shipping Ltd"])
    nodes = {n["id"]: n for n in g["nodes"]}
    assert nodes["C-002"] == {
        "id": "C-002", "label": "Marek Halloran", "type": "subject", "riskLevel": "medium"
    }  # fmt: skip
    assert nodes["CP-201"]["riskLevel"] == "hit"
    assert {nodes[i]["riskLevel"] for i in ("CP-202", "CP-203")} <= {"low", "medium"}
    assert {e["source"] for e in g["edges"]} == {"C-002"}
    assert {e["target"] for e in g["edges"]} == {"CP-201", "CP-202", "CP-203"}
    assert sum(e["txnCount"] for e in g["edges"]) == 12
    rows = network.transactions("CASE-002", "CP-201")["rows"]
    assert len(rows) == next(e["txnCount"] for e in g["edges"] if e["target"] == "CP-201")
    total = next(e["totalAmount"] for e in g["edges"] if e["target"] == "CP-201")
    assert total == sum(r["amount"] for r in rows)


def test_screening_status_lists_counterparty_hit_names_until_cleared():
    status = json.loads(asyncio.run(screening.handle("status CASE-002", None, CAPS)))
    assert status == {"unadjudicated": 1, "needs_info": 0, "hit_names": ["Corvane Shipping Ltd"]}
    # Case 1's only hit is the customer (not a counterparty), so no red counterparty.
    assert (
        json.loads(asyncio.run(screening.handle("status CASE-001", None, CAPS)))["hit_names"] == []
    )
    tools.adjudicate("CASE-002", "CP-201:WL-002", "false_match", "Different registry")
    assert tools.status("CASE-002")["hit_names"] == []


def test_open_renders_the_network_with_the_screening_hit_in_red():
    agents_up("kyc", "screening", "adverse_media")
    msgs = send(agent.app(), {"text": "open CASE-002"}, caps=CAPS)
    [net] = [
        m
        for m in msgs
        if m.get("createSurface", {}).get("surfaceId") == "orchestrator-network-CASE-002"
    ]
    nodes = {n["id"]: n for n in net["createSurface"]["dataModel"]["network"]["nodes"]}
    assert nodes["CP-201"]["riskLevel"] == "hit"
    assert agent.ownership.owner("orchestrator-network-CASE-002") == "orchestrator"


def test_open_without_the_aml_catalog_sends_no_network():
    agents_up("kyc", "screening", "adverse_media")
    msgs = send(agent.app(), {"text": "open CASE-002"})  # renderer advertises basic only
    assert not [m for m in msgs if "orchestrator-network" in json.dumps(m)]


def test_open_with_screening_down_still_renders_the_network_and_says_so():
    agents_up("kyc", "adverse_media")
    msgs = send(agent.app(), {"text": "open CASE-002"}, caps=CAPS)
    [net] = [
        m
        for m in msgs
        if m.get("createSurface", {}).get("surfaceId") == "orchestrator-network-CASE-002"
    ]
    assert "unavailable" in json.dumps(net)
    assert all(
        n["riskLevel"] != "hit" for n in net["createSurface"]["dataModel"]["network"]["nodes"]
    )


def click(node_id, case_id="CASE-002", surface_id=None):
    return act(
        "open_counterparty",
        surface_id or f"orchestrator-network-{case_id}",
        {"caseId": case_id, "nodeId": node_id},
        source="network",
    )


def test_node_click_fills_the_transactions_table_and_is_audited():
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    send(app, {"text": "open CASE-002"}, caps=CAPS)
    [msg] = send(app, click("CP-201"), caps=CAPS)
    upd = msg["updateDataModel"]
    assert (upd["surfaceId"], upd["path"]) == ("orchestrator-network-CASE-002", "/drilldown")
    assert "Corvane Shipping Ltd" in upd["value"]["title"]
    assert upd["value"]["rows"] and all(r["date"] and r["amount"] for r in upd["value"]["rows"])
    [row] = [
        r for r in audit.rows(agent.db.get(), "CASE-002") if r["action"] == "open_counterparty"
    ]
    assert row["owning_agent"] == "orchestrator"


def test_node_click_for_another_cases_counterparty_is_rejected():
    agents_up("kyc", "screening", "adverse_media")
    app = agent.app()
    send(app, {"text": "open CASE-002"}, caps=CAPS)
    assert send(app, click("CP-101"), caps=CAPS) == []
    [row] = [r for r in audit.rows(agent.db.get(), "CASE-002") if r["action"] == "rejected_action"]
    assert "CP-101" in row["reason"]


def test_node_click_context_is_validated():
    assert guard.ACTION_CONTEXTS["open_counterparty"][0] == "orchestrator"
    action = json.loads(json.dumps(click("x' OR 1=1")["data"][0]["action"]))
    try:
        guard.parse_action(action)
    except ValueError:
        pass
    else:
        raise AssertionError("a bad nodeId must be refused")
