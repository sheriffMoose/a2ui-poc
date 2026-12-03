import asyncio

import pytest
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.utils import validate_payload

from app.aml.kyc import agent, tools

CAPS = {"1.0": {"supportedCatalogIds": [BasicCatalog().catalog_id]}}


def test_expected_vs_actual_within_profile():
    r = tools.expected_vs_actual("CASE-001")
    assert r == {
        "expected_monthly": 4000.0,
        "actual_monthly_avg": pytest.approx(3896.67, abs=0.01),
        "ratio": pytest.approx(0.97, abs=0.01),
        "flag": False,
    }


def test_expected_vs_actual_far_above_profile():
    r = tools.expected_vs_actual("CASE-003")
    assert r["actual_monthly_avg"] == 52600.0
    assert r["ratio"] == pytest.approx(17.53, abs=0.01)
    assert r["flag"] is True


def test_open_builds_a_valid_kyc_surface():
    [msg] = asyncio.run(agent.handle("open CASE-003", None, CAPS))
    validate_payload([BasicCatalog()], [msg])
    surface = msg["createSurface"]
    assert surface["surfaceId"] == "kyc-CASE-003"
    assert surface["dataModel"]["profile"]["occupation"] == "Freelance graphic designer"
    assert surface["dataModel"]["activity"]["flag"] is True
    assert surface["dataModel"]["refresh"]["flagged"] is False


def test_flag_action_marks_refresh_flagged_and_persists():
    action = {
        "name": "flag_kyc_refresh",
        "surfaceId": "kyc-CASE-003",
        "context": {"caseId": "CASE-003"},
    }
    [msg] = asyncio.run(agent.handle(None, action, CAPS))
    assert msg["updateDataModel"]["surfaceId"] == "kyc-CASE-003"
    assert msg["updateDataModel"]["path"] == "/refresh"
    assert msg["updateDataModel"]["value"]["flagged"] is True
    [reopened] = asyncio.run(agent.handle("open CASE-003", None, CAPS))
    assert reopened["createSurface"]["dataModel"]["refresh"]["flagged"] is True


def test_unknown_case_or_action_gets_no_ui():
    assert asyncio.run(agent.handle("open CASE-999", None, CAPS)) == []
    assert asyncio.run(agent.handle(None, {"name": "drop_tables", "context": {}}, CAPS)) == []
