import pytest
from a2ui.core.basic_catalog.v1_0 import BasicCatalog

from aml.orchestrator import guard

BASIC = [BasicCatalog()]


def create(surface_id, component="Text"):
    return {
        "version": "1.0",
        "createSurface": {
            "surfaceId": surface_id,
            "catalogId": BasicCatalog().catalog_id,
            "components": [{"id": "root", "component": component, "text": "hi"}],
        },
    }


def update(surface_id):
    return {
        "version": "1.0",
        "updateDataModel": {"surfaceId": surface_id, "path": "/x", "value": 1},
    }


def test_accepts_own_surface_and_records_owner():
    o = guard.Ownership()
    accepted, rejected = o.accept("kyc", [create("kyc-CASE-001"), update("kyc-CASE-001")], BASIC)
    assert len(accepted) == 2 and rejected == []
    assert o.owner("kyc-CASE-001") == "kyc"


def test_rejects_surface_without_the_agent_prefix():
    o = guard.Ownership()
    accepted, [r] = o.accept("kyc", [create("screening-CASE-001")], BASIC)
    assert accepted == [] and "prefix" in r["reason"]
    assert o.owner("screening-CASE-001") is None


def test_rejects_update_to_a_surface_another_agent_owns():
    o = guard.Ownership()
    o.accept("kyc", [create("kyc-CASE-001")], BASIC)
    # A rogue agent named "kyc-CASE" would pass a naive prefix check; ownership still stops it.
    o.owners["kyc-CASE-002"] = "kyc"
    accepted, [r] = o.accept("kyc-CASE", [update("kyc-CASE-002")], BASIC)
    assert accepted == [] and r["reason"] == "not owner"


def test_update_to_unowned_surface_rejected():
    o = guard.Ownership()
    accepted, [r] = o.accept("kyc", [update("kyc-CASE-009")], BASIC)
    assert accepted == [] and r["reason"] == "not owner"
    accepted, [r] = o.accept(
        "kyc", [{"version": "1.0", "deleteSurface": {"surfaceId": "kyc-CASE-009"}}], BASIC
    )
    assert accepted == [] and r["reason"] == "not owner"


def test_kyc_cannot_update_screening_surface():
    o = guard.Ownership()
    o.accept("screening", [create("screening-CASE-001")], BASIC)
    accepted, rejected = o.accept(
        "kyc", [update("screening-CASE-001"), create("screening-CASE-001")], BASIC
    )
    assert accepted == [] and len(rejected) == 2
    assert o.owner("screening-CASE-001") == "screening"


def test_rejects_unknown_component():
    o = guard.Ownership()
    accepted, [r] = o.accept("kyc", [create("kyc-CASE-001", "ScriptTag")], BASIC)
    assert accepted == [] and "ScriptTag" in r["reason"]
    assert o.owner("kyc-CASE-001") is None


def test_rejects_message_without_surface():
    accepted, [r] = guard.Ownership().accept("kyc", [{"version": "1.0"}], BASIC)
    assert accepted == [] and r["reason"] == "no surfaceId"


def action(**over):
    return {
        "name": "flag_kyc_refresh",
        "surfaceId": "kyc-CASE-001",
        "sourceComponentId": "flag_btn",
        "timestamp": "2026-12-03T10:00:00Z",
        "context": {"caseId": "CASE-001"},
    } | over


def test_valid_action_passes():
    assert guard.parse_action(action())["context"] == {"caseId": "CASE-001"}


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "drop_tables"},
        {"context": {"caseId": "CASE-001", "extra": "x"}},
        {"context": {"caseId": "../etc"}},
        {"context": {"caseId": "CASE-002"}},  # case does not match the surface
        {"surfaceId": 5},
    ],
)
def test_invalid_action_is_refused(bad):
    with pytest.raises(ValueError):
        guard.parse_action(action(**bad))
