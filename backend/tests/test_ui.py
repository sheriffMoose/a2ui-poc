from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.utils import validate_payload

from sar import actions, store, tools, ui


def test_create_surface_valid_v1(db):
    sections = actions.open_case(db, "CASE-001")
    msg = ui.create_surface(
        tools.get_case("CASE-001"),
        tools.summarize_activity("CASE-001"),
        sections,
        store.audit_rows(db, "CASE-001"),
    )
    validate_payload([BasicCatalog()], [msg])
    assert msg["version"] == "1.0"
    cs = msg["createSurface"]
    assert cs["surfaceId"] == ui.surface_id("CASE-001") == "sar-CASE-001"
    assert any(c["id"] == "root" for c in cs["components"])
    assert cs["dataModel"]["progress"]["label"] == "0 / 7 sections approved"
    assert [s["key"] for s in cs["dataModel"]["sections"]] == ["who"]
