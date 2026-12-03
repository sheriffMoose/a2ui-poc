import pytest
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.utils import validate_payload

from sar import actions, store, ui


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
    assert set(updates) == {"/sections/0", "/progress", n}
    assert updates["/sections/0"]["status"] == "approved"
    assert updates["/progress"]["label"] == "1 / 7 sections approved"
    assert updates[n]["action"] == "approve"


def test_approve_twice_is_idempotent(db):
    actions.handle(db, act())
    n = len(store.audit_rows(db, "CASE-001"))
    assert actions.handle(db, act()) == []
    assert len(store.audit_rows(db, "CASE-001")) == n
    assert approved(db) == 1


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
    assert what["validationLabel"] == "1 unsupported claims"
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
    assert set(updates) == {"/sections/0", "/progress", n}
    selected = updates["/sections/0"]["selectedEvidence"]
    assert (selected["txn_id"], selected["amount"]) == ("TXN-000001", 9569.0)
    assert "TXN-000001" in selected["details"]
    assert updates[n]["action"] == "show_evidence"
    kyc = actions.handle(db, act(name="show_evidence", evidenceId="KYC-S001"))
    assert paths(kyc)["/sections/0"]["selectedEvidence"]["name"] == "Dana Whitfield"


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
