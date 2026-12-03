"""`orchestrator-disposition-<case>`: the final decision with a mandatory reason, gated on the
screening `status` (ruling R4): Escalate / Close need 0 unadjudicated and 0 needs-info hits,
Request more info needs 0 unadjudicated. One disposition per case (`dispositions` table)."""

from datetime import UTC, datetime

from a2ui.builder.v1_0 import (
    Action,
    ActionEvent,
    Button,
    Card,
    CheckRule,
    Column,
    DataBinding,
    Not,
    Regex,
    Required,
    Row,
    Text,
    TextField,
)
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.core.schema.v1_0 import CreateSurface, CreateSurfaceMessage

from app.aml.orchestrator.audit import DEMO_USER
from app.common import db
from app.common.a2ui import HTML_TAG, update

DECISIONS = {
    "escalate_to_sar": "Escalate to SAR",
    "close_no_concern": "Close – no concern",
    "request_more_info": "Request more info",
}
NEEDS = {"escalate_to_sar": "clearOk", "close_no_concern": "clearOk", "request_more_info": "infoOk"}
BLOCKED = {
    "clearOk": "Needs every screening hit adjudicated, none on Needs info.",
    "infoOk": "Needs every screening hit adjudicated.",
}


def surface_id(case_id: str) -> str:
    return f"orchestrator-disposition-{case_id}"


def gate(status: dict | None) -> dict:
    """The gate from screening's status reply (untrusted: anything malformed blocks)."""
    u, n = (status or {}).get("unadjudicated"), (status or {}).get("needs_info")
    if type(u) is not int or type(n) is not int:
        text = "Screening status unavailable: disposition is blocked."
        return {"clearOk": False, "infoOk": False, "status": text}
    text = f"Screening: {u} unadjudicated, {n} needs info."
    return {"clearOk": u == 0 and n == 0, "infoOk": u == 0, "status": text}


def allowed(decision: str, g: dict) -> bool:
    return g[NEEDS[decision]] is True


def _table():
    conn = db.get()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS dispositions (case_id TEXT PRIMARY KEY, decision TEXT,"
        " reason TEXT, ts TEXT, user TEXT)"
    )
    return conn


def get(case_id: str) -> dict | None:
    row = _table().execute("SELECT * FROM dispositions WHERE case_id = ?", (case_id,)).fetchone()
    return dict(row) if row else None


def save(case_id: str, decision: str, reason: str) -> dict:
    """Stores the case's one disposition; sqlite3.IntegrityError if it already has one."""
    conn = _table()
    ts = datetime.now(UTC).isoformat(timespec="seconds")
    conn.execute(
        "INSERT INTO dispositions VALUES (?, ?, ?, ?, ?)",
        (case_id, decision, reason, ts, DEMO_USER),
    )
    conn.commit()
    return get(case_id)


def final(row: dict | None) -> dict:
    if not row:
        return {"label": "", "reason": "", "by": ""}
    by = f"{row['user']} · {row['ts']}"
    return {"label": DECISIONS[row["decision"]], "reason": row["reason"], "by": by}


def surface(case_id: str, g: dict, row: dict | None) -> dict:
    reason = DataBinding(path="/reason")
    buttons = [
        Button(
            id=decision,
            child=Text(text=label),
            variant="primary" if decision == "escalate_to_sar" else "default",
            action=Action(
                event=ActionEvent(
                    name="disposition",
                    context={"caseId": case_id, "decision": decision, "reason": reason},
                )
            ),
            checks=[
                CheckRule(condition=Required(value=reason), message="Reason required."),
                CheckRule(  # the server's rule too: no HTML tags (a plain "<" is fine)
                    condition=Not(value=Regex(value=reason, pattern=HTML_TAG)),
                    message="No HTML tags in the reason.",
                ),
                CheckRule(
                    condition=DataBinding(path=f"/gate/{NEEDS[decision]}"),
                    message=BLOCKED[NEEDS[decision]],
                ),
            ],
            extensions={"quietChecks": True},  # the failed check is a tooltip
        )
        for decision, label in DECISIONS.items()
    ]
    root = Card(
        id="root",
        child=Column(
            children=[
                Text(text="## Disposition"),
                Text(text=DataBinding(path="/gate/status"), variant="caption"),
                Column(
                    children=[
                        TextField(
                            label="Disposition reason (required)",
                            value=reason,
                            extensions={"richText": True},
                        ),
                        Row(children=buttons),
                    ],
                    extensions={"showIf": "/open"},
                ),
                # Read-only once decided (hideWhenEmpty: nothing while open).
                Text(
                    text=DataBinding(path="/final/label"),
                    extensions={"badge": True, "hideWhenEmpty": True},
                ),
                Text(text=DataBinding(path="/final/reason"), extensions={"hideWhenEmpty": True}),
                Text(
                    text=DataBinding(path="/final/by"),
                    variant="caption",
                    extensions={"hideWhenEmpty": True},
                ),
            ]
        ),
    )
    message = CreateSurfaceMessage(
        create_surface=CreateSurface(
            surface_id=surface_id(case_id),
            catalog_id=BasicCatalog().catalog_id,
            components=root.flatten(),
            data_model={"gate": g, "reason": "", "open": row is None, "final": final(row)},
        )
    )
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)


def decided(case_id: str, row: dict) -> list[dict]:
    return [update(surface_id(case_id), "/open", False),
            update(surface_id(case_id), "/final", final(row))]  # fmt: skip
