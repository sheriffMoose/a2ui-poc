import json
import re

import pytest
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.utils import validate_payload

from app.sar import actions, store, tools, ui


@pytest.fixture(autouse=True)
def opened(db):
    actions.open_case(db, "CASE-001")


def act(name="approve", case_id="CASE-001", section="who", **extra):
    return {
        "name": name,
        "surfaceId": "sar-CASE-001",
        "sourceComponentId": "approve_btn",
        "timestamp": "2026-12-03T10:00:00Z",
        "context": {"caseId": case_id, "sectionKey": section, **extra},
    }


def approved(db):
    return ui.progress(store.get_sections(db, "CASE-001"))["approved"]


def next_audit(db):
    return f"/audit/{len(store.audit_rows(db, 'CASE-001'))}"


def paths(msgs):
    return {m["updateDataModel"]["path"]: m["updateDataModel"]["value"] for m in msgs}


def test_open_case_drafts_all_sections_with_audit(db):
    assert [s["key"] for s in store.get_sections(db, "CASE-001")] == store.SECTION_KEYS
    rows = store.audit_rows(db, "CASE-001")
    assert [(r["section"], r["action"]) for r in rows] == [(k, "draft") for k in store.SECTION_KEYS]
    assert {(r["model"], r["prompt_version"]) for r in rows} == {("mock", "sar-v1")}
    actions.open_case(db, "CASE-001")  # reopening drafts nothing new
    assert len(store.audit_rows(db, "CASE-001")) == 7


def test_approve_updates_section_progress_audit(db):
    n = next_audit(db)
    msgs = actions.handle(db, act())
    validate_payload([BasicCatalog()], msgs)
    assert all(list(m) == ["version", "updateDataModel"] for m in msgs)
    updates = paths(msgs)
    assert set(updates) == {
        "/sections/0/status",
        "/sections/0/statusIcon",
        "/sections/0/actionable",
        "/progress",
        n,
    }
    assert updates["/sections/0/status"] == "approved"
    assert updates["/progress"] == {"approved": 1, "total": 7}
    assert updates[n]["action"] == "approve"


def test_finished_section_refuses_actions_until_regenerated(db):
    assert section(db, "who")["actionable"] is True
    assert paths(actions.handle(db, act()))["/sections/0/actionable"] is False
    for extra in ({}, {"name": "reject", "reasonCode": "tone"},
                  {"name": "approve_with_changes", "text": "x [KYC-S001]."}):  # fmt: skip
        n = next_audit(db)
        assert list(paths(actions.handle(db, act(**extra)))) == [n]
        row = store.audit_rows(db, "CASE-001")[-1]
        assert row["action"] == "rejected_payload" and "is approved" in row["note"]
    assert approved(db) == 1
    up = paths(actions.handle(db, act(name="regenerate", instruction="again")))
    assert up["/sections/0"]["status"] == "draft" and up["/sections/0"]["actionable"] is True
    assert up["/progress"]["approved"] == 0
    actions.handle(db, act(name="reject", reasonCode="tone"))
    assert section(db, "who")["actionable"] is False


def assert_rejected(db, raw):
    n = next_audit(db)
    msgs = actions.handle(db, raw)
    assert [m["updateDataModel"]["path"] for m in msgs] == [n]
    assert store.audit_rows(db, "CASE-001")[-1]["action"] == "rejected_payload"
    assert approved(db) == 0


def test_action_case_mismatch_rejected(db):
    assert_rejected(db, act(case_id="CASE-002"))


def test_unknown_field_rejected(db):
    assert_rejected(db, act(sql="DROP TABLE cases"))


def test_unknown_section_rejected(db):
    assert_rejected(db, act(section="nope"))


def test_bad_action_name_rejected(db):
    assert_rejected(db, act(name="delete_case"))


def test_unknown_case_rejected_without_case_audit(db):
    raw = act(case_id="CASE-999") | {"surfaceId": "sar-CASE-999"}
    assert actions.handle(db, raw) == []
    assert store.audit_rows(db, "CASE-999") == []
    rows = db.execute("SELECT case_id, action FROM audit WHERE action != 'draft'").fetchall()
    assert rows == [(None, "rejected_payload")]


def test_approve_blocked_when_unsupported(db):
    what = store.get_sections(db, "CASE-001")[1]
    assert (what["key"], what["unsupportedCount"]) == ("what", 1)
    assert what["validationLabel"] == "1 unsupported claim"
    n = next_audit(db)
    msgs = actions.handle(db, act(section="what"))
    assert list(paths(msgs)) == [n]
    assert paths(msgs)[n]["action"] == "approve_blocked"
    assert store.get_sections(db, "CASE-001")[1]["status"] == "draft"
    assert approved(db) == 0


def test_show_evidence_sets_selected(db):
    n = next_audit(db)
    msgs = actions.handle(db, act(name="show_evidence", evidenceId="TXN-000001"))
    validate_payload([BasicCatalog()], msgs)
    updates = paths(msgs)
    assert set(updates) == {"/sections/0/selectedEvidence", n}
    selected = updates["/sections/0/selectedEvidence"]
    assert (selected["txn_id"], selected["amount"]) == ("TXN-000001", 9569.0)
    assert "TXN-000001" in selected["details"]
    assert updates[n]["action"] == "show_evidence"
    kyc = actions.handle(db, act(name="show_evidence", evidenceId="KYC-S001"))
    assert paths(kyc)["/sections/0/selectedEvidence"]["name"] == "Dana Whitfield"


def test_show_evidence_keeps_inputs(db):
    s = section(db, "who")
    s["draftText"], s["instruction"] = "unsaved", "typed"
    store.save_section(db, "CASE-001", s)
    msgs = actions.handle(db, act(name="show_evidence", evidenceId="TXN-000001"))
    assert not any(p in ("/sections/0", "/progress") for p in paths(msgs))
    assert (section(db, "who")["draftText"], section(db, "who")["instruction"]) == (
        "unsaved",
        "typed",
    )


def test_approve_with_unsaved_edit_is_blocked(db):
    text = section(db, "who")["text"]
    n = next_audit(db)
    msgs = actions.handle(db, act(draftText=text + " unsaved"))
    assert list(paths(msgs)) == [n]
    assert paths(msgs)[n]["action"] == "approve_blocked_unsaved_edit"
    assert section(db, "who")["status"] == "draft"
    assert paths(actions.handle(db, act(draftText=text)))["/sections/0/status"] == "approved"


def test_oversized_edit_rejected(db):
    assert_rejected(db, act(name="regenerate", instruction="x" * 20_001))
    assert_rejected(db, act(name="reject", reasonCode="other", notes="x" * 20_001))
    assert_rejected(db, act(name="approve_with_changes", text="x" * 20_001))


def test_show_evidence_not_cited_in_section_rejected(db):
    assert_rejected(db, act(name="show_evidence", evidenceId="TXN-000077"))


def test_draft_citing_unknown_id_gets_no_chip(db, monkeypatch):
    text = "The subject was paid by a shell company [TXN-999999] [TXN-000001]."
    monkeypatch.setattr(actions.drafter, "draft", lambda *a: (text, "mock"))
    section, _ = actions.new_section("how", "CASE-001")
    assert [c["id"] for c in section["citations"]] == ["TXN-000001"]
    assert section["claims"][0]["reason"] == "unknown id TXN-999999"


def test_show_evidence_unknown_id_rejected(db):
    # Simulate a stored section whose citations include an id that is not in the case.
    who = store.get_sections(db, "CASE-001")[0]
    who["citations"].append({"id": "TXN-999999", "section": "who"})
    store.save_section(db, "CASE-001", who)
    assert_rejected(db, act(name="show_evidence", evidenceId="TXN-999999"))


def section(db, key):
    return next(s for s in store.get_sections(db, "CASE-001") if s["key"] == key)


def test_approve_with_changes_saves_diff(db):
    old = section(db, "why")["text"]
    new = old + " Extra sentence."
    msgs = actions.handle(db, act(name="approve_with_changes", section="why", text=new))
    validate_payload([BasicCatalog()], msgs)
    row = [r for r in store.audit_rows(db, "CASE-001") if r["action"] == "edit"][-1]
    assert (row["before"], row["after"]) == (old, new)
    assert "+Extra sentence." in row["diff"] and row["diff"].startswith("--- before")
    s = section(db, "why")
    assert (s["text"], s["draftText"], s["status"]) == (new, new, "approved")
    assert all(c["section"] == "why" for c in s["citations"]) and s["citations"]


def test_edit_revalidates(db):
    msgs = actions.handle(db, act(name="approve_with_changes", text="Moved $1.00 [TXN-000001]."))
    assert paths(msgs)["/progress"]["approved"] == 0
    s = section(db, "who")
    assert (s["status"], s["unsupportedCount"]) == ("draft", 1)
    assert [c["id"] for c in s["citations"]] == ["TXN-000001"]
    actions.handle(db, act(name="approve_with_changes", text=""))  # empty: unsupported, no error
    assert section(db, "who")["unsupportedCount"] == 1


def test_only_regenerate_reopens_a_finished_section(db):
    actions.handle(db, act(section="who"))
    actions.handle(db, act(name="reject", section="when", reasonCode="tone"))
    for key in ("who", "when"):
        status = section(db, key)["status"]
        for extra in ({}, {"name": "reject", "reasonCode": "tone"},
                      {"name": "approve_with_changes", "text": "x [KYC-S001]."}):  # fmt: skip
            actions.handle(db, act(section=key, **extra))
            assert section(db, key)["status"] == status
        actions.handle(db, act(name="edit_save", section=key, text="x"))  # no such action
        assert store.audit_rows(db, "CASE-001")[-1]["action"] == "rejected_payload"
        assert section(db, key)["status"] == status
        actions.handle(db, act(name="regenerate", section=key, instruction="again"))
        assert section(db, key)["status"] == "draft"


def test_html_in_notes_or_text_is_refused(db):
    for extra in (
        {"name": "reject", "reasonCode": "other", "notes": "see <img src=x onerror=1>"},
        {"name": "reject", "reasonCode": "other", "notes": "</p>"},
        {"name": "reject", "reasonCode": "other", "notes": "<!-- x -->"},
        {"name": "approve_with_changes", "text": "Paid <b>cash</b> [KYC-S001]."},
    ):
        assert_rejected(db, act(**extra))
    # A plain less-than is fine.
    actions.handle(db, act(name="reject", reasonCode="other", notes="amounts < 10 000 and 3<4"))
    assert section(db, "who")["status"] == "rejected"


def test_approve_with_unchanged_text_is_refused(db):
    n = len(store.audit_rows(db, "CASE-001"))
    assert_rejected(db, act(name="approve_with_changes", text=section(db, "who")["text"]))
    assert "no changes" in store.audit_rows(db, "CASE-001")[-1]["note"]
    assert [r["action"] for r in store.audit_rows(db, "CASE-001")[n:]] == ["rejected_payload"]


def test_regenerate_case1_what_becomes_supported(db):
    n = next_audit(db)
    msgs = actions.handle(
        db, act(name="regenerate", section="what", instruction="only use cited deposits")
    )
    validate_payload([BasicCatalog()], msgs)
    assert set(paths(msgs)) == {"/sections/1", "/progress", n}
    s = section(db, "what")
    assert (s["unsupportedCount"], s["status"], s["instruction"]) == (0, "draft", "")
    row = store.audit_rows(db, "CASE-001")[-1]
    assert (row["action"], row["note"], row["model"], row["prompt_version"]) == (
        "regenerate", "only use cited deposits", "mock", "sar-v1",
    )  # fmt: skip
    assert row["before"] != row["after"] and row["diff"]
    assert [c["id"] for c in s["citations"]] and s["citations"][0]["section"] == "what"
    assert actions.handle(db, act(section="what"))  # approve now allowed
    assert section(db, "what")["status"] == "approved"


def test_reject_requires_reason(db):
    for extra in ({}, {"reasonCode": ""}, {"reasonCode": "nope"}, {"reasonCode": "other"},
                  {"reasonCode": "other", "notes": "  "}):  # fmt: skip
        assert_rejected(db, act(name="reject", **extra))
    assert_rejected(db, act(name="regenerate", instruction=" "))
    msgs = actions.handle(db, act(name="reject", reasonCode="other", notes="Wrong amounts"))
    assert paths(msgs)["/sections/0"]["status"] == "rejected"
    assert paths(msgs)["/progress"]["approved"] == 0
    row = store.audit_rows(db, "CASE-001")[-1]
    assert (row["action"], row["note"]) == ("reject", "other: Wrong amounts")
    actions.handle(db, act(name="reject", section="what", reasonCode="incorrect"))
    assert store.audit_rows(db, "CASE-001")[-1]["note"] == "incorrect"
    actions.handle(db, act(name="regenerate", instruction="again"))
    assert section(db, "who")["status"] == "draft"


def test_updates_touch_only_that_section(db):
    for name, extra in [
        ("regenerate", {"instruction": "again"}),
        ("reject", {"reasonCode": "tone"}),
    ]:
        n = len(store.audit_rows(db, "CASE-001"))
        got = set(paths(actions.handle(db, act(name=name, section="when", **extra))))
        assert got == {"/sections/2", "/progress", f"/audit/{n}"}, name


def test_regenerate_drafter_failure_is_audited(db, monkeypatch):
    def boom(*a):
        raise RuntimeError("model endpoint down")

    monkeypatch.setattr(actions.drafter, "draft", boom)
    before = section(db, "when")
    n = next_audit(db)
    msgs = actions.handle(db, act(name="regenerate", section="when", instruction="again"))
    assert list(paths(msgs)) == [n]
    row = store.audit_rows(db, "CASE-001")[-1]
    assert (row["action"], row["section"], row["note"]) == (
        "regenerate_failed", "when", "model endpoint down",
    )  # fmt: skip
    assert section(db, "when") == before


def approve_all(db):
    for key in store.SECTION_KEYS:
        if key == "what":
            actions.handle(
                db, act(name="regenerate", section="what", instruction="only use cited deposits")
            )
        actions.handle(db, act(section=key))


def assemble(db):
    return actions.handle(db, act(name="assemble", section=None))


def test_assemble_requires_all_approved(db):
    actions.handle(db, act(section="who"))
    n = next_audit(db)
    assert list(paths(assemble(db))) == [n]
    assert store.audit_rows(db, "CASE-001")[-1]["action"] == "assemble_blocked"
    assert actions.assembled(db, "CASE-001") is None


def test_assemble_markdown_has_7_headings(db):
    approve_all(db)
    n = next_audit(db)
    msgs = assemble(db)
    validate_payload([BasicCatalog()], msgs)
    updates = paths(msgs)
    assert set(updates) == {"/assembled", n}
    md = updates["/assembled"]["markdown"]
    headings = [line for line in md.splitlines() if line.startswith("## ")]
    assert headings == [f"## {k.title()}" for k in store.SECTION_KEYS]
    assert section(db, "how")["text"] in md
    assert updates[n]["action"] == "assemble"


def test_export_json_shape(db):
    approve_all(db)
    assemble(db)
    doc = actions.assembled(db, "CASE-001")
    assert set(doc) == {"case_id", "assembled_at", "assembled_by", "prompt_version", "sections",
                        "markdown"}  # fmt: skip
    assert (doc["case_id"], doc["assembled_by"], doc["prompt_version"]) == (
        "CASE-001", "demo.investigator", "sar-v1",
    )  # fmt: skip
    assert [s["key"] for s in doc["sections"]] == store.SECTION_KEYS
    assert set(doc["sections"][0]) == {"key", "title", "text", "citations"}
    assert "TXN-000001" in doc["sections"][0]["citations"] + doc["sections"][1]["citations"]


def test_renderer_error_is_audited(db):
    n = next_audit(db)
    err = {"code": "UNKNOWN_COMPONENT_TYPE", "message": "bad", "surfaceId": "sar-CASE-001"}
    assert list(paths(actions.renderer_error(db, err))) == [n]
    row = store.audit_rows(db, "CASE-001")[-1]
    assert (row["action"], row["note"]) == ("renderer_error", "UNKNOWN_COMPONENT_TYPE: bad")


def test_status_icon_values(db):
    sections = {s["key"]: s for s in store.get_sections(db, "CASE-001")}
    assert sections["who"]["statusIcon"] == "info"  # draft, supported
    assert sections["what"]["statusIcon"] == "error"  # 1 unsupported claim
    assert paths(actions.handle(db, act()))["/sections/0/statusIcon"] == "check"
    msgs = actions.handle(db, act(name="reject", section="when", reasonCode="missing"))
    assert paths(msgs)["/sections/2"]["statusIcon"] == "close"


def test_audit_rows_have_time_and_hasdiff(db):
    n = next_audit(db)
    row = paths(actions.handle(db, act()))[n]
    assert re.fullmatch(r"\d\d:\d\d:\d\d", row["time"]) and row["hasDiff"] is False
    text = store.get_sections(db, "CASE-001")[1]["text"] + " More."
    n = next_audit(db)
    row = paths(actions.handle(db, act(name="approve_with_changes", section="what", text=text)))[n]
    assert row["hasDiff"] is True and row["time"] == row["ts"][11:19]


def test_approve_with_changes_saves_then_approves(db):
    text = section(db, "why")["text"] + " Reviewed by investigator."
    n = len(store.audit_rows(db, "CASE-001"))
    msgs = actions.handle(db, act(name="approve_with_changes", section="why", text=text))
    validate_payload([BasicCatalog()], msgs)
    up = paths(msgs)
    assert up["/sections/4"]["status"] == "approved" and up["/sections/4"]["text"] == text
    assert up["/sections/4"]["draftText"] == text and up["/sections/4"]["edited"] is False
    assert up["/progress"]["approved"] == 1
    assert [up[f"/audit/{n}"]["action"], up[f"/audit/{n + 1}"]["action"]] == ["edit", "approve"]
    assert (
        up[f"/audit/{n}"]["hasDiff"] and "+Reviewed by investigator." in up[f"/audit/{n}"]["diff"]
    )


def test_approve_with_changes_unsupported_stays_draft(db):
    text = section(db, "what")["text"] + " Noted."  # still 1 unsupported claim
    n = len(store.audit_rows(db, "CASE-001"))
    up = paths(actions.handle(db, act(name="approve_with_changes", section="what", text=text)))
    assert up["/sections/1"]["status"] == "draft" and up["/sections/1"]["unsupportedCount"] == 1
    assert [up[f"/audit/{n}"]["action"], up[f"/audit/{n + 1}"]["action"]] == [
        "edit",
        "approve_blocked",
    ]
    assert up[f"/audit/{n + 1}"]["note"] == "1 unsupported claim"
    assert_rejected(db, act(name="approve_with_changes", section="what"))  # no text


def test_reject_note_keeps_markdown_lists_as_blocks():
    assert actions.reject_note("other", " **x** ") == "other: **x**"
    assert actions.reject_note("other", "- a\n- b") == "other:\n\n- a\n- b"
    assert actions.reject_note("tone", None) == "tone"


def test_validation_label_reads_verified(db):
    labels = {s["key"]: s["validationLabel"] for s in store.get_sections(db, "CASE-001")}
    assert labels["who"] == "Verified" and labels["what"] == "1 unsupported claim"


def test_narrative_button_label_follows_the_assembly(db):
    approve_all(db)
    first = paths(assemble(db))["/assembled"]
    assert (first["buttonLabel"], first["buttonIcon"]) == ("Regenerate SAR narrative", "refresh")
    n = len([r for r in store.audit_rows(db, "CASE-001") if r["action"] == "assemble"])
    again = paths(assemble(db))  # Regenerate: the same action, a new audit row
    assert again["/assembled"]["markdown"] == first["markdown"]
    assert len([r for r in store.audit_rows(db, "CASE-001") if r["action"] == "assemble"]) == n + 1
    stale = paths(actions.handle(db, act(name="regenerate", section="who", instruction="x")))
    assert stale["/assembled"]["buttonLabel"] == "Generate SAR narrative"
    assert assemble(db) and "/assembled" not in paths(assemble(db))  # 6/7: refused


OLD_KEYS = ["citations", "claims", "draftText", "instruction", "key", "reason", "selectedEvidence",
            "status", "text", "title", "unsupportedCount", "validationLabel"]  # fmt: skip


def save_old_shape(db):
    """Rewrites every stored section to the shape older code saved (exactly OLD_KEYS)."""
    actions.open_case(db, "CASE-001")
    rows = db.execute("SELECT key, data FROM sections WHERE case_id = 'CASE-001'").fetchall()
    for key, data in rows:
        s = {k: v for k, v in json.loads(data).items() if k in OLD_KEYS}
        s["reason"] = None
        db.execute("UPDATE sections SET data = ? WHERE key = ?", (json.dumps(s), key))
    db.commit()


def test_open_case_normalises_old_shape_sections(db):
    save_old_shape(db)
    raw = json.loads(db.execute("SELECT data FROM sections LIMIT 1").fetchone()[0])
    assert sorted(raw) == OLD_KEYS
    for s in actions.open_case(db, "CASE-001"):
        assert s["rejectReason"] == [] and s["rejectNotes"] == "" and s["edited"] is False
        assert s["statusIcon"] and s["actionable"] is True and s["description"]


def test_surface_section_bindings_exist_in_old_shape_section(db):
    save_old_shape(db)
    msg = ui.create_surface(tools.get_case("CASE-001"), tools.summarize_activity("CASE-001"),
                            actions.open_case(db, "CASE-001"), [])  # fmt: skip
    comps = {c["id"]: c for c in msg["createSurface"]["components"]}
    found: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            if "component" in node:  # FormatString interpolations like ${title}
                found.update(re.findall(r"\$\{([^}/]+)", json.dumps(node)))
            if isinstance(node.get("@path"), str) and not node["@path"].startswith("/"):
                found.add(node["@path"].split("/")[0])
            ch = node.get("children")
            if isinstance(ch, dict) and not ch["path"].startswith("/"):
                found.add(ch["path"])  # its template is another scope: not walked
            for k, v in node.items():
                if k in ("child", "trigger", "content"):
                    walk(comps[v])
                elif k == "children" and isinstance(v, list):
                    [walk(comps[i]) for i in v]
                elif k == "@metadata":
                    ext = v.get("extensions", {})
                    found.update(
                        str(ext[e]).split("|")[0]
                        for e in ("showIf", "editedFlag", "savedPath")
                        if e in ext
                    )
                elif k != "children":
                    walk(v)
        elif isinstance(node, list):
            [walk(v) for v in node]

    walk(comps["root__section_card"])
    assert {"edited", "rejectReason", "rejectNotes", "draftText", "hasCitations", "title"} <= found
    section = actions.open_case(db, "CASE-001")[0]
    assert found - set(section) == set()


def test_normalise_derives_draft_text_and_edited():
    base = {"key": "who", "title": "Who", "text": "a", "status": "draft"}
    old = ui.normalise_section(base)
    assert (old["draftText"], old["edited"]) == ("a", False)
    unsaved = ui.normalise_section(base | {"draftText": "b"})
    assert unsaved["edited"] is True  # Approve is disabled


def test_actions_work_on_old_shape_sections(db):
    save_old_shape(db)
    assert actions.handle(db, act("regenerate"))


def test_renderer_error_repeats_audited_once(db):
    err = {"code": "EXPRESSION_ERROR", "message": "x", "surfaceId": "sar-CASE-001"}
    n = len(store.audit_rows(db, "CASE-001"))
    assert len(actions.renderer_error(db, err)) == 1
    assert [actions.renderer_error(db, dict(err)) for _ in range(19)] == [[]] * 19
    assert len(store.audit_rows(db, "CASE-001")) == n + 1
    assert len(actions.renderer_error(db, err | {"message": "y"})) == 1
