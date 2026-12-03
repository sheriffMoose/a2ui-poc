"""Opens cases and handles A2UI actions from the browser. Every payload is untrusted."""

import difflib
import re
import sqlite3
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from sar import drafter, store, tools, ui, validator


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


def new_section(key: str, case_id: str, instructions: str | None = None) -> tuple[dict, str]:
    """Drafts and validates one section; returns (section item, model name)."""
    d = tools.draft_section(key, case_id, instructions)
    return build_section(key, case_id, d["text"], d["claims"]), d["model"]


def build_section(key: str, case_id: str, text: str, claims: list[dict]) -> dict:
    """A fresh draft-status section item for `text` (inputs reset, chips from the text's ids)."""
    d = {"text": text, "claims": claims}
    bad = sum(not c["supported"] for c in claims)
    known = set(evidence_ids(tools.get_case(case_id)))
    # Chips only for ids in the case (unknown ids stay as unsupported claims). Each citation
    # carries its section key: inside the chip template `@path` can't reach the section.
    ids = dict.fromkeys(validator.ID.findall(d["text"]))
    citations = [{"id": c, "section": key} for c in ids if c in known]
    return {
        "key": key,
        "title": key.title(),
        "text": d["text"],
        "draftText": d["text"],
        "status": "draft",
        "citations": citations,
        "claims": d["claims"],
        "unsupportedCount": bad,
        "validationLabel": "Supported" if bad == 0 else f"{bad} unsupported claims",
        "instruction": "",
        "reason": "",
        "selectedEvidence": None,
    }


def open_case(conn: sqlite3.Connection, case_id: str) -> list[dict]:
    """Returns the case's sections, drafting (and auditing) any that are not drafted yet."""
    drafted = {s["key"] for s in store.get_sections(conn, case_id)}
    for key in store.SECTION_KEYS:
        if key not in drafted:
            section, model = new_section(key, case_id)
            store.save_section(conn, case_id, section)
            store.log_action(
                conn,
                case_id=case_id,
                section=key,
                action="draft",
                after=section["text"],
                model=model,
                prompt_version=drafter.PROMPT_VERSION,
            )
    return store.get_sections(conn, case_id)


def evidence_ids(case: dict) -> dict[str, dict]:
    """Every citable id in the case -> its txn or KYC record."""
    return {t["txn_id"]: t for t in case["transactions"]} | {
        s["kyc_id"]: s for s in case["subjects"]
    }


def evidence(record: dict, evidence_id: str) -> dict:
    """The record behind a chip, plus a Markdown `details` string for the modal."""
    lines = [
        f"- {k.replace('_', ' ')}: {f'{v:,.2f}' if isinstance(v, float) else v}"
        for k, v in record.items()
    ]
    return record | {"details": "\n".join([f"### {evidence_id}", "", *lines])}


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
        section = sections[index]
        eid = action.context.evidenceId
        if action.name == "show_evidence" and eid not in {c["id"] for c in section["citations"]}:
            raise ValueError(f"evidence {eid!r} is not cited in section {key!r}")
        record = evidence_ids(store.get_case(conn, case_id)).get(eid)
        if action.name == "show_evidence" and record is None:
            raise ValueError(f"evidence {eid!r} is not in case {case_id}")
        ctx = action.context
        if action.name == "edit_save" and ctx.text is None:
            raise ValueError("edit_save needs text")
        if action.name == "regenerate" and not (ctx.instruction or "").strip():
            raise ValueError("regenerate needs a non-empty instruction")
        if action.name == "reject" and not (ctx.reason or "").strip():
            raise ValueError("reject needs a non-empty reason")
    except (ValidationError, ValueError) as e:
        return reject(conn, raw, e)

    if action.name == "show_evidence":
        section["selectedEvidence"] = evidence(record, eid)
        row = store.log_action(conn, case_id=case_id, section=key, action="show_evidence", note=eid)
    elif action.name == "approve":
        if section["status"] == "approved":
            return []
        if section["unsupportedCount"] > 0:
            # The UI disables Approve via @checks, but the UI is never trusted.
            row = store.log_action(
                conn,
                case_id=case_id,
                section=key,
                action="approve_blocked",
                note=section["validationLabel"],
            )
            return [ui.update(case_id, f"/audit/{audit_index(conn, case_id)}", row)]
        before, section["status"] = section["status"], "approved"
        row = store.log_action(
            conn, case_id=case_id, section=key, action="approve", before=before, after="approved"
        )
    elif action.name == "edit_save":
        before = section["text"]
        claims = validator.validate(ctx.text, store.get_case(conn, case_id))
        section = build_section(key, case_id, ctx.text, claims)
        row = store.log_action(
            conn, case_id=case_id, section=key, action="edit", before=before, after=ctx.text,
            diff=text_diff(before, ctx.text),
        )  # fmt: skip
    elif action.name == "regenerate":
        before = section["text"]
        section, model = new_section(key, case_id, ctx.instruction)
        row = store.log_action(
            conn, case_id=case_id, section=key, action="regenerate", before=before,
            after=section["text"], diff=text_diff(before, section["text"]), note=ctx.instruction,
            model=model, prompt_version=drafter.PROMPT_VERSION,
        )  # fmt: skip
    elif action.name == "reject":
        before, section["status"] = section["status"], "rejected"
        row = store.log_action(
            conn, case_id=case_id, section=key, action="reject", before=before, after="rejected",
            note=ctx.reason,
        )  # fmt: skip
    else:
        return []  # shortcut: assemble lands in Task 5.
    store.save_section(conn, case_id, section)
    sections[index] = section  # edit/regenerate replace the item
    n = audit_index(conn, case_id)
    return ui.section_updates(case_id, index, section, ui.progress(sections), row, n)


NL = chr(10)


def text_diff(before: str, after: str) -> str:
    """Unified diff with one line per sentence (drafts are single paragraphs)."""

    def split(t):
        return re.split(r"(?<=\.)\s+", t.strip())

    return NL.join(difflib.unified_diff(split(before), split(after), "before", "after", ""))


def audit_index(conn: sqlite3.Connection, case_id: str) -> int:
    """Index of the newest audit row in the case's /audit array."""
    return len(store.audit_rows(conn, case_id)) - 1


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
    return [ui.update(case_id, f"/audit/{audit_index(conn, case_id)}", row)]
