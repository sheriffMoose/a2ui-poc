"""Opens cases and handles A2UI actions from the browser. Every payload is untrusted."""

import difflib
import json
import logging
import re
import sqlite3
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.sar import drafter, store, tools, ui, validator

logger = logging.getLogger(__name__)


MAX_TEXT = 20_000
HTML_TAG = re.compile(r"<[a-zA-Z/!]")  # a plain "<" (less-than) is fine
REJECT_REASONS = store.REJECT_REASONS


class ActionContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    caseId: str
    sectionKey: str | None = None
    text: str | None = Field(None, max_length=MAX_TEXT)
    draftText: str | None = Field(None, max_length=MAX_TEXT)  # approve: the unsaved editor text
    instruction: str | None = Field(None, max_length=MAX_TEXT)
    reasonCode: str | None = None  # reject: a REJECT_REASONS key
    notes: str | None = Field(None, max_length=MAX_TEXT)  # reject: required for "other"
    evidenceId: str | None = None


class Action(BaseModel):
    name: Literal[
        "approve",
        "approve_with_changes",
        "regenerate",
        "reject",
        "show_evidence",
        "assemble",
    ]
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
    section = {
        "key": key,
        "title": key.title(),
        "text": d["text"],
        "draftText": d["text"],
        "status": "draft",
        "citations": citations,
        "claims": d["claims"],
        "unsupportedCount": bad,
        "validationLabel": "Verified" if bad == 0 else f"{bad} unsupported claim{'s' * (bad > 1)}",
        "instruction": "",
        "edited": False,  # draftText != text; the client sets it while typing
        "rejectReason": [],
        "rejectNotes": "",
        "selectedEvidence": None,
    }
    return section | ui.status_fields(section)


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
        if action.name == "assemble":
            if key is not None or not sections:
                raise ValueError(f"assemble takes no section and an opened case ({case_id})")
        else:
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
        finishing = ("approve", "approve_with_changes", "reject")
        if action.name in finishing and section["status"] != "draft":
            # Approved or rejected: only regenerate (back to draft) is allowed.
            raise ValueError(f"section {key!r} is {section['status']}: regenerate it first")
        if action.name == "approve_with_changes" and ctx.text is None:
            raise ValueError("approve_with_changes needs text")
        if action.name == "approve_with_changes" and ctx.text == section["text"]:
            raise ValueError("approve_with_changes with no changes: use approve")
        # Text and notes are Markdown, never HTML: a tag is refused at the boundary.
        for field in ("text", "notes"):
            if HTML_TAG.search(getattr(ctx, field) or ""):
                raise ValueError(f"{field} contains an HTML tag")
        if action.name == "regenerate" and not (ctx.instruction or "").strip():
            raise ValueError("regenerate needs a non-empty instruction")
        if action.name == "reject" and ctx.reasonCode not in REJECT_REASONS:
            raise ValueError(f"reject needs a reason code in {list(REJECT_REASONS)}")
        if action.name == "reject" and ctx.reasonCode == "other" and not (ctx.notes or "").strip():
            raise ValueError("reject with reason other needs notes")
    except (ValidationError, ValueError) as e:
        return reject(conn, raw, e)

    if action.name == "assemble":
        return assemble(conn, case_id, sections)
    if action.name == "approve_with_changes":
        return approve_with_changes(conn, case_id, sections, index, ctx.text)
    if action.name == "show_evidence":
        # Only the modal's data: sending the whole item would reset the unsaved inputs.
        row = store.log_action(conn, case_id=case_id, section=key, action="show_evidence", note=eid)
        section["selectedEvidence"] = evidence(record, eid)
        store.save_section(conn, case_id, section)
        return [
            ui.update(case_id, f"/sections/{index}/selectedEvidence", section["selectedEvidence"]),
            audit_update(conn, case_id, row),
        ]
    elif action.name == "approve":
        if ctx.draftText is not None and ctx.draftText != section["text"]:
            row = store.log_action(
                conn,
                case_id=case_id,
                section=key,
                action="approve_blocked_unsaved_edit",
                note="save the edit before approving",
            )
            return [audit_update(conn, case_id, row)]
        if section["unsupportedCount"] > 0:
            # The UI disables Approve via @checks, but the UI is never trusted.
            row = store.log_action(
                conn,
                case_id=case_id,
                section=key,
                action="approve_blocked",
                note=section["validationLabel"],
            )
            return [audit_update(conn, case_id, row)]
        before, section["status"] = section["status"], "approved"
        section |= ui.status_fields(section)
        row = store.log_action(
            conn, case_id=case_id, section=key, action="approve", before=before, after="approved"
        )
    elif action.name == "regenerate":
        before = section["text"]
        try:
            section, model = new_section(key, case_id, ctx.instruction)
        except Exception as e:  # noqa: BLE001 - a failing model/endpoint must not break the surface
            logger.warning("regenerate %s/%s failed: %s", case_id, key, e)
            row = store.log_action(
                conn, case_id=case_id, section=key, action="regenerate_failed", note=str(e)[:500]
            )
            return [audit_update(conn, case_id, row)]
        row = store.log_action(
            conn, case_id=case_id, section=key, action="regenerate", before=before,
            after=section["text"], diff=text_diff(before, section["text"]), note=ctx.instruction,
            model=model, prompt_version=drafter.PROMPT_VERSION,
        )  # fmt: skip
    else:  # reject
        before, section["status"] = section["status"], "rejected"
        section |= ui.status_fields(section)
        row = store.log_action(
            conn, case_id=case_id, section=key, action="reject", before=before, after="rejected",
            note=reject_note(ctx.reasonCode, ctx.notes),
        )  # fmt: skip
    store.save_section(conn, case_id, section)
    sections[index] = section  # edit/regenerate replace the item
    n = audit_index(conn, case_id)
    updates = ui.section_updates(case_id, index, section, ui.progress(sections), row, n)
    if action.name == "approve":
        # Status only: the whole item would reset the section's unsaved inputs.
        updates[0:1] = [
            ui.update(case_id, f"/sections/{index}/{k}", section[k])
            for k in ("status", "statusIcon", "actionable")
        ]
    if latest_assembly(conn, case_id):
        updates.append(ui.update(case_id, "/assembled", ui.assembled()))  # preview is stale
    return updates


def reject_note(code: str, notes: str | None) -> str:
    """The audit note: the reason code, then the notes (Markdown; notes with several lines,
    such as a list, go in their own paragraph so they still render as a block)."""
    notes = (notes or "").strip()
    if not notes:
        return code
    return f"{code}:{NL * 2 if NL in notes else ' '}{notes}"


def approve_with_changes(
    conn: sqlite3.Connection, case_id: str, sections: list[dict], index: int, text: str
) -> list[dict]:
    """Saves `text` (audited edit with diff), then approves it if fully supported, else blocks."""
    old = sections[index]
    key, before = old["key"], old["text"]
    section = build_section(
        key, case_id, text, validator.validate(text, store.get_case(conn, case_id))
    )
    rows = [
        store.log_action(conn, case_id=case_id, section=key, action="edit", before=before,
                         after=text, diff=text_diff(before, text))
    ]  # fmt: skip
    if section["unsupportedCount"] == 0:
        section["status"] = "approved"
        section |= ui.status_fields(section)
        rows.append(store.log_action(conn, case_id=case_id, section=key, action="approve",
                                     before="draft", after="approved"))  # fmt: skip
    else:
        rows.append(store.log_action(conn, case_id=case_id, section=key, action="approve_blocked",
                                     note=section["validationLabel"]))  # fmt: skip
    store.save_section(conn, case_id, section)
    sections[index] = section
    first = audit_index(conn, case_id) - len(rows) + 1
    updates = [
        ui.update(case_id, f"/sections/{index}", section),
        ui.update(case_id, "/progress", ui.progress(sections)),
    ] + [ui.update(case_id, f"/audit/{first + i}", ui.audit_item(r)) for i, r in enumerate(rows)]
    if latest_assembly(conn, case_id):
        updates.append(ui.update(case_id, "/assembled", ui.assembled()))  # preview is stale
    return updates


NL = chr(10)


def assemble(conn: sqlite3.Connection, case_id: str, sections: list[dict]) -> list[dict]:
    """Joins the 7 approved sections into the SAR narrative; refused while any is not approved."""
    pending = [s["key"] for s in sections if s["status"] != "approved"]
    if pending:
        row = store.log_action(
            conn, case_id=case_id, section=None, action="assemble_blocked",
            note="not approved: " + ", ".join(pending),
        )  # fmt: skip
        return [audit_update(conn, case_id, row)]
    markdown = (NL + NL).join(
        [f"# SAR narrative – {case_id}", "_SYNTHETIC DATA – POC_"]
        + [f"## {s['title']}{NL}{NL}{s['text']}" for s in sections]
    )
    doc = {
        "case_id": case_id,
        "assembled_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "assembled_by": store.DEMO_USER,
        "prompt_version": drafter.PROMPT_VERSION,
        "sections": [
            {
                "key": s["key"],
                "title": s["title"],
                "text": s["text"],
                "citations": [c["id"] for c in s["citations"]],
            }
            for s in sections
        ],
        "markdown": markdown,
    }
    # The audit row keeps the assembled document: it is what export serves.
    row = store.log_action(
        conn, case_id=case_id, section=None, action="assemble", after=json.dumps(doc)
    )
    return [
        ui.update(case_id, "/assembled", ui.assembled(markdown)),
        audit_update(conn, case_id, row),
    ]


def latest_assembly(conn: sqlite3.Connection, case_id: str) -> dict | None:
    """The latest assembled document of the case, current or not, or None."""
    rows = [r for r in store.audit_rows(conn, case_id) if r["action"] == "assemble"]
    return json.loads(rows[-1]["after"]) if rows else None


def assembled(conn: sqlite3.Connection, case_id: str) -> dict | None:
    """The latest assembled document, only while it still matches the approved sections."""
    doc = latest_assembly(conn, case_id)
    current = [(s["key"], s["text"]) for s in store.get_sections(conn, case_id)
               if s["status"] == "approved"]  # fmt: skip
    if doc and current == [(s["key"], s["text"]) for s in doc["sections"]]:
        return doc
    return None


def renderer_error(conn: sqlite3.Connection, error: dict) -> list[dict]:
    """A renderer error reported by the browser (untrusted): log, audit, show in the audit panel."""
    logger.warning("A2UI renderer error: %s", error)
    return reject(conn, error, f"{error.get('code')}: {error.get('message')}", "renderer_error")


def text_diff(before: str, after: str) -> str:
    """Unified diff with one line per sentence (drafts are single paragraphs)."""

    def split(t):
        return re.split(r"(?<=\.)\s+", t.strip())

    return NL.join(
        difflib.unified_diff(split(before), split(after), "before", "after", lineterm="")
    )


def audit_update(conn: sqlite3.Connection, case_id: str, row: dict) -> dict:
    """The update appending `row` (the newest audit row) to the case's /audit array."""
    return ui.update(case_id, f"/audit/{audit_index(conn, case_id)}", ui.audit_item(row))


def audit_index(conn: sqlite3.Connection, case_id: str) -> int:
    """Index of the newest audit row in the case's /audit array."""
    return len(store.audit_rows(conn, case_id)) - 1


def reject(conn: sqlite3.Connection, raw, error, action: str = "rejected_payload") -> list[dict]:
    # Log against the surface's case only if that case exists, so forged ids can't add case rows.
    surface = raw.get("surfaceId") if isinstance(raw, dict) else None
    case_id = surface.removeprefix("sar-") if isinstance(surface, str) else None
    try:
        store.get_case(conn, case_id)
    except KeyError:
        case_id = None
    row = store.log_action(
        conn, case_id=case_id, section=None, action=action, note=str(error)[:500]
    )
    if not case_id or not store.get_sections(conn, case_id):
        return []
    return [audit_update(conn, case_id, row)]
