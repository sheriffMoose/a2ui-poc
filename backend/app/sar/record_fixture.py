"""Records real server replies for the frontend tests (mock mode, in-memory DB).
Run `uv run python -m app.sar.record_fixture` after changing the surface or the actions."""

import json
from pathlib import Path

from app.sar import actions, store, tools, ui

OUT = Path(__file__).resolve().parents[3] / "frontend" / "src" / "fixtures" / "case-001.json"

if __name__ == "__main__":
    conn = tools.conn = store.init_db(":memory:")
    case_id = "CASE-001"
    sections = actions.open_case(conn, case_id)
    open_reply = [
        ui.create_surface(
            tools.get_case(case_id),
            tools.summarize_activity(case_id),
            sections,
            store.audit_rows(conn, case_id),
        )
    ]
    approve = {
        "name": "approve",
        "surfaceId": ui.surface_id(case_id),
        "sourceComponentId": "approve_btn",
        "timestamp": "2026-12-03T10:00:00Z",
        "context": {"caseId": case_id, "sectionKey": "who"},
    }
    fixture = {"open": open_reply, "approveWho": actions.handle(conn, approve)}
    text = json.dumps(fixture, indent=2, ensure_ascii=False) + "\n"
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")
