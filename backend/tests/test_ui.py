from typing import get_args

from a2ui.builder.v1_0.catalogs.basic import IconName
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
    assert [s["key"] for s in cs["dataModel"]["sections"]] == store.SECTION_KEYS
    comps = {c["id"]: c for c in cs["components"]}
    approve = next(c for i, c in comps.items() if i.endswith("approve_btn"))
    assert approve["@checks"][0]["condition"] == {
        "@call": "numeric",
        "args": {"value": {"@path": "unsupportedCount"}, "max": 0},
    }
    chip = next(c for i, c in comps.items() if i.endswith("evidence_chip"))
    assert chip["action"]["event"]["context"]["evidenceId"] == {"@path": "id"}
    assert any(c["component"] == "Modal" for c in comps.values())
    assert comps["root__assemble_btn"]["@checks"][0]["condition"] == {
        "@call": "numeric",
        "args": {"value": {"@path": "/progress/approved"}, "min": 7},
    }
    assert comps["root__assemble_btn"]["action"]["event"]["name"] == "assemble"
    assert comps["root__assembled_text"]["text"] == {"@path": "/assembled/markdown"}
    assert cs["dataModel"]["assembled"] == {"markdown": ""}


def surface(db):
    sections = actions.open_case(db, "CASE-001")
    return ui.create_surface(
        tools.get_case("CASE-001"),
        tools.summarize_activity("CASE-001"),
        sections,
        store.audit_rows(db, "CASE-001"),
    )


def test_surface_validates(db):
    validate_payload([BasicCatalog()], [surface(db)])


def test_layout_b_rail_tagged(db):
    comps = {c["id"]: c for c in surface(db)["createSurface"]["components"]}
    root = comps["root"]
    assert root["component"] == "Row"
    main, rail = (comps[i] for i in root["children"])
    assert main["component"] == rail["component"] == "Column"
    assert rail["@metadata"] == {"extensions": {"layout": "rail"}}
    assert rail["weight"] < main["weight"]


def test_only_enum_icon_names(db):
    enum = set(get_args(get_args(IconName)[0]))
    cs = surface(db)["createSurface"]
    names = [c["name"] for c in cs["components"] if c["component"] == "Icon"]
    literals = [n for n in names if isinstance(n, str)]
    assert literals and set(literals) <= enum
    assert {"@path": "statusIcon"} in names
    assert {s["statusIcon"] for s in cs["dataModel"]["sections"]} <= enum
    assert all("time" in r and "hasDiff" in r for r in cs["dataModel"]["audit"])


def test_sticky_header_accordion_and_footer(db):
    cs = surface(db)["createSurface"]
    comps = {c["id"]: c for c in cs["components"]}
    ext = {i: c.get("@metadata", {}).get("extensions", {}) for i, c in comps.items()}
    header = comps["root__header"]
    assert ext["root__header"] == {"layout": "stickyHeader"}
    generate = comps["root__assemble_btn"]
    assert generate["variant"] == "primary" and generate["action"]["event"]["name"] == "assemble"
    assert "root__progress_card" in comps and "assemble" not in str(comps["root__progress_card"])
    assert header["component"] == "Card"
    assert ext["root__section_card"] == {"accordion": True}
    editor = comps["root__narrative_field"]
    assert editor["component"] == "TextField" and editor["value"] == {"@path": "draftText"}
    assert ext["root__narrative_field"] == {"editedFlag": "edited", "savedPath": "text"}
    names = {
        c["action"]["event"]["name"]
        for c in comps.values()
        if c["component"] == "Button" and "event" in c.get("action", {})
    }
    assert {"approve", "approve_with_changes", "reject", "regenerate"} <= names
    assert "edit_save" not in names
    picker = next(c for c in comps.values() if c["component"] == "ChoicePicker")
    assert [o["value"] for o in picker["options"]] == list(actions.REJECT_REASONS)
    assert all(s["edited"] is False for s in cs["dataModel"]["sections"])
