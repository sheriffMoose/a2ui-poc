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


def test_approve_updates_section_progress_audit(db):
    msgs = actions.handle(db, act())
    validate_payload([BasicCatalog()], msgs)
    assert all(list(m) == ["version", "updateDataModel"] for m in msgs)
    updates = {m["updateDataModel"]["path"]: m["updateDataModel"]["value"] for m in msgs}
    assert set(updates) == {"/sections/0", "/progress", "/audit/0"}
    assert updates["/sections/0"]["status"] == "approved"
    assert updates["/progress"]["label"] == "1 / 7 sections approved"
    assert updates["/audit/0"]["action"] == "approve"


def test_approve_twice_is_idempotent(db):
    actions.handle(db, act())
    assert actions.handle(db, act()) == []
    assert len(store.audit_rows(db, "CASE-001")) == 1
    assert approved(db) == 1


def assert_rejected(db, raw):
    msgs = actions.handle(db, raw)
    assert [m["updateDataModel"]["path"] for m in msgs] == ["/audit/0"]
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
    rows = db.execute("SELECT case_id, action FROM audit").fetchall()
    assert rows == [(None, "rejected_payload")]
