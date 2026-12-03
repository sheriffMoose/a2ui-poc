from typing import get_args

from a2ui.builder.v1_0.catalogs.basic import IconName
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.utils import validate_payload

from app.sar import actions, store, tools, ui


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
    assert cs["dataModel"]["progress"] == {"approved": 0, "total": 7}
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
    assert comps["root__assembled_text"]["text"] == {"@path": "/assembled/body"}
    assert cs["dataModel"]["assembled"] == {
        "markdown": "",
        "body": "",
        "buttonLabel": "Generate SAR narrative",
        "buttonIcon": "star",
    }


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
    assert comps["root__rail"]["children"] == ["root__audit_panel"]  # progress: header badge
    assert not any(e.get("progressBar") for e in ext.values())
    assert header["component"] == "Card"
    assert ext["root__list_1"] == {"accordion": True} and "root__section_card" in str(
        comps["root__list_1"]
    )
    editor = comps["root__narrative_field"]
    assert editor["component"] == "TextField" and editor["value"] == {"@path": "draftText"}
    assert ext["root__narrative_field"] == {
        "editedFlag": "edited",
        "savedPath": "text",
        "hideLabel": True,
    }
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


def test_badges_and_finished_section_footer(db):
    comps = {c["id"]: c for c in surface(db)["createSurface"]["components"]}
    ext = {i: c.get("@metadata", {}).get("extensions", {}) for i, c in comps.items()}
    badges = [comps[i]["text"] for i, e in ext.items() if e.get("badge")]
    assert {"@path": "validationLabel"} in badges and {"@path": "status"} in badges
    assert any("Approved ${/progress/approved}/7" in str(b) for b in badges)
    gated = next(c for i, c in comps.items() if ext[i].get("showIf") == "actionable")
    assert gated["component"] == "Row"
    assert {comps[k]["id"] for k in gated["children"]} >= {
        "root__approve_btn",
        "root__approve_with_changes_btn",
    }
    assert "root__regenerate_btn" not in str(gated)


def test_reject_notes_are_rich_text_only_there(db):
    comps = surface(db)["createSurface"]["components"]
    rich = [c["id"] for c in comps if c.get("@metadata", {}).get("extensions", {}).get("richText")]
    assert rich == ["root__reject_notes"]


def test_word_diff_segments():
    segs = ui.word_diff("The cat sat down.", "The black cat sat.")
    assert [(s["op"], s["text"]) for s in segs] == [
        ("equal", "The"),
        ("insert", " black"),
        ("equal", " cat "),
        ("delete", "sat down."),
        ("insert", "sat."),
    ]
    assert all(s[s["op"]] is True for s in segs)  # booleans for showIf
    assert ui.word_diff("x " * 5000, "y " * 5000) is None  # too long: unified diff only


def test_audit_item_diff_views():
    row = {"ts": "2026-12-03T10:00:00+00:00", "action": "edit", "before": "a b", "after": "a c",
           "diff": "-a b\n+a c"}  # fmt: skip
    item = ui.audit_item(row)
    assert item["hasSegments"] and not item["unifiedOnly"]
    assert [s["op"] for s in item["beforeSegments"]] == ["equal", "delete"]
    assert [s["op"] for s in item["afterSegments"]] == ["equal", "insert"]
    assert row["diff"] == "-a b\n+a c"  # the unified diff stays as it is
    plain = ui.audit_item({"ts": row["ts"], "action": "approve"})
    assert not plain["hasSegments"] and not plain["unifiedOnly"] and plain["diffSegments"] == []


def test_audit_labels():
    ts = "2026-12-03T10:00:00+00:00"
    assert (
        ui.audit_item({"ts": ts, "action": "approve", "section": "why"})["label"] == "Approve · Why"
    )
    assert (
        ui.audit_item({"ts": ts, "action": "approve_blocked", "section": "who"})["actionLabel"]
        == "Approve blocked"
    )
    assert ui.audit_item({"ts": ts, "action": "rejected_payload", "section": None})["label"] == (
        "Rejected payload"
    )


def test_section_descriptions_and_scroll_hints(db):
    cs = surface(db)["createSurface"]
    assert [s["description"] for s in cs["dataModel"]["sections"]][:2] == [
        "Subjects, accounts and relationships involved",
        "The suspicious activity and amounts",
    ]
    comps = cs["components"]
    scroll = {c.get("@metadata", {}).get("extensions", {}).get("scroll") for c in comps}
    assert {"end", "capped"} <= scroll
    assert any(c.get("text") == "#### Evidence" for c in comps)


def test_diff_dialog_has_two_views_and_no_labels(db):
    comps = surface(db)["createSurface"]["components"]
    ext = [c.get("@metadata", {}).get("extensions", {}) for c in comps]
    assert {"diffViews": True} in ext
    assert {e.get("diffView") for e in ext} >= {"suggested", "sideBySide"}
    assert not any(c.get("text") in ("Before", "After") for c in comps)
    assert not any(c["component"] == "Tabs" for c in comps)


def test_ai_marker_is_a_toned_icon_after_the_title(db):
    comps = {c["id"]: c for c in surface(db)["createSurface"]["components"]}
    star = next(c for c in comps.values() if c["component"] == "Icon" and c.get("name") == "star")
    assert star["@metadata"] == {"extensions": {"tone": "ai"}}
    row = next(c for c in comps.values() if star["id"] in (c.get("children") or []))
    assert row["children"][-1] == star["id"] and row["justify"] == "spaceBetween"


def test_section_header_and_narrative_row(db):
    cs = surface(db)["createSurface"]
    comps = {c["id"]: c for c in cs["components"]}
    ext = {i: c.get("@metadata", {}).get("extensions", {}) for i, c in comps.items()}
    header = next(i for i, e in ext.items() if "accordionHeader" in e)
    assert ext[header]["accordionHeader"] == "title"
    assert "## ${title}" not in str(comps)  # plain title: Accordion.Heading is the heading
    assert ext["root__narrative_field"]["hideLabel"] is True
    evidence = next(i for i, e in ext.items() if e.get("showIf") == "hasCitations")
    assert "#### Evidence" in str([comps[k] for k in comps[evidence]["children"]])
    assert {s["hasCitations"] for s in cs["dataModel"]["sections"]} == {True}
    assert ext["root__assemble_btn"] == {"quietChecks": True}
