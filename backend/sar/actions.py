"""Opens cases and handles A2UI actions from the browser. Every payload is untrusted."""

import re
import sqlite3
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from sar import drafter, store, ui, validator

CITATION = re.compile(r"\[((?:KYC-S|TXN-)\d+)\]")


class ActionContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    caseId: str
    sectionKey: str | None = None
    text: str | None = None
    instruction: str | None = None
    reason: str | None = None
    evidenceId: str | None = None


class Action(BaseModel):
    name: Literal["approve", "edit_save", "regenerate", "reject", "show_evidence", "assemble"]
    surfaceId: str
    sourceComponentId: str
    timestamp: str
    context: ActionContext


def new_section(key: str, case: dict) -> dict:
    text, _model = drafter.draft(key, case, None)
    claims = validator.validate(text, case)
    bad = sum(not c["supported"] for c in claims)
    return {
        "key": key,
        "title": key.title(),
        "text": text,
        "draftText": text,
        "status": "draft",
        "citations": [{"id": c} for c in dict.fromkeys(CITATION.findall(text))],
        "claims": claims,
        "unsupportedCount": bad,
        "validationLabel": "Supported" if bad == 0 else f"{bad} unsupported claims",
        "instruction": "",
        "reason": "",
        "selectedEvidence": None,
    }


def open_case(conn: sqlite3.Connection, case_id: str) -> list[dict]:
    """Returns the case's sections, drafting `who` first if nothing is drafted (this slice)."""
    sections = store.get_sections(conn, case_id)
    if not sections:
        sections = [new_section("who", store.get_case(conn, case_id))]
        store.save_section(conn, case_id, sections[0])
    return sections


def handle(conn: sqlite3.Connection, raw: dict) -> list[dict]:
    try:
        action = Action.model_validate(raw)
        case_id, key = action.context.caseId, action.context.sectionKey
        if action.surfaceId != ui.surface_id(case_id):
            raise ValueError(f"surfaceId {action.surfaceId} does not match caseId {case_id}")
        sections = store.get_sections(conn, case_id)
        index = next((i for i, s in enumerate(sections) if s["key"] == key), None)
        if index is None:
            raise ValueError(f"unknown section {key!r} for {case_id}")
    except (ValidationError, ValueError) as e:
        return reject(conn, raw, e)

    if action.name != "approve":
        return []  # shortcut: edit/regenerate/reject/evidence/assemble land in Tasks 3-5.
    section = sections[index]
    if section["status"] == "approved":
        return []
    before, section["status"] = section["status"], "approved"
    store.save_section(conn, case_id, section)
    row = store.log_action(
        conn, case_id=case_id, section=key, action="approve", before=before, after="approved"
    )
    n = len(store.audit_rows(conn, case_id)) - 1
    return ui.section_updates(case_id, index, section, ui.progress(sections), row, n)


def reject(conn: sqlite3.Connection, raw, error: Exception) -> list[dict]:
    # Log against the surface's case only if that case exists, so forged ids can't add case rows.
    surface = raw.get("surfaceId") if isinstance(raw, dict) else None
    case_id = surface.removeprefix("sar-") if isinstance(surface, str) else None
    try:
        store.get_case(conn, case_id)
    except KeyError:
        case_id = None
    row = store.log_action(
        conn, case_id=case_id, section=None, action="rejected_payload", note=str(error)[:500]
    )
    if not case_id or not store.get_sections(conn, case_id):
        return []
    n = len(store.audit_rows(conn, case_id)) - 1
    return [ui.update(case_id, f"/audit/{n}", row)]
