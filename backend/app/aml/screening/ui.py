"""The hit-adjudication panel (surface `screening-<case>`), built with the v1.0 basic catalog."""

from a2ui.builder.v1_0 import (
    Action,
    ActionEvent,
    Button,
    Card,
    CheckRule,
    Column,
    DataBinding,
    Required,
    Row,
    Text,
    TextField,
)
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.core.schema.v1_0 import CreateSurface, CreateSurfaceMessage

from app.aml.screening.tools import DECISIONS, tally
from app.common.a2ui import update

LEVELS = {"hit": "hit (score ≥ 90)", "possible": "possible hit (score 80–89)"}


def surface_id(case_id: str) -> str:
    return f"screening-{case_id}"


def status(hits: list[dict], done: dict) -> str:
    if not hits:
        return "No watchlist hits (all scores < 80)."
    t = tally(hits, done)
    return f"{t['unadjudicated']} of {len(hits)} hits unadjudicated, {t['needs_info']} needs info"


def item(h: dict, a: dict | None) -> dict:
    """A hit's data: `open` until adjudicated, then the decision label (a badge) and reason."""
    return {
        "hitId": h["hit_id"],
        "reason": "",
        "open": a is None,
        "decision": DECISIONS[a["decision"]] if a else "",
        "adjudication": f"{a['reason']} ({a['ts']})" if a else "Not adjudicated yet",
    }


def field_row(label: str, ours, theirs, differs: bool) -> Row:
    cells = [label, ours or "—", theirs or "—"]
    if differs:
        cells = [label, f"**{ours}**", f"**{theirs}**"]
    children = [Text(text=c, weight=1) for c in cells]
    children.append(Text(text="differs" if differs else " ", variant="caption", weight=1))
    return Row(children=children)


def hit_card(case_id: str, i: int, h: dict) -> Card:
    p, e = h["party"], h["entry"]
    reason = DataBinding(path=f"/hits/{i}/reason")
    alias = f" (alias {e['matched_name']})" if e["matched_name"] != e["name"] else ""
    buttons = [
        Button(
            id=f"{decision}_{i}",
            child=Text(text=label),
            variant="primary" if decision == "true_match" else "default",
            action=Action(
                event=ActionEvent(
                    name="adjudicate_hit",
                    context={
                        "caseId": case_id,
                        "hitId": h["hit_id"],
                        "decision": decision,
                        "reason": reason,
                    },
                )
            ),
            checks=[CheckRule(condition=Required(value=reason), message="Reason required")],
        )
        for decision, label in DECISIONS.items()
    ]
    return Card(
        child=Column(
            children=[
                Text(text=f"### {p['role']} {p['name']} vs {e['list_name']}"),
                Text(
                    text=f"Score {h['score']:.1f} · {LEVELS[h['level']]}",
                    variant="caption",
                    extensions={"badge": True},
                ),
                field_row("**Field**", f"**{p['role']}**", "**List entity**", False),
                field_row("Name", p["name"], e["name"] + alias, False),
                field_row("DOB", p["dob"], e["dob"], "dob" in h["differs"]),
                field_row(
                    "Nationality", p["nationality"], e["nationality"], "nationality" in h["differs"]
                ),
                # Re-adjudication isn't offered in the UI (the server still accepts it).
                Column(
                    children=[
                        TextField(label="Reason (required)", value=reason),
                        Row(children=buttons),
                    ],
                    extensions={"showIf": f"/hits/{i}/open"},
                ),
                Text(
                    text=DataBinding(path=f"/hits/{i}/decision"),
                    extensions={"badge": True, "hideWhenEmpty": True},
                ),
                Text(text=DataBinding(path=f"/hits/{i}/adjudication"), variant="caption"),
            ]
        )
    )


def panel(case_id: str, hits: list[dict], done: dict) -> dict:
    root = Card(
        id="root",
        child=Column(
            children=[
                Text(text="## Screening"),
                Text(text=DataBinding(path="/status"), variant="caption"),
                *(hit_card(case_id, i, h) for i, h in enumerate(hits)),
            ]
        ),
    )
    message = CreateSurfaceMessage(
        create_surface=CreateSurface(
            surface_id=surface_id(case_id),
            catalog_id=BasicCatalog().catalog_id,
            components=root.flatten(),
            data_model={
                "status": status(hits, done),
                "hits": [item(h, done.get(h["hit_id"])) for h in hits],
            },
        )
    )
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)


def adjudicated(case_id: str, i: int, a: dict, hits: list[dict], done: dict) -> list[dict]:
    return [
        update(surface_id(case_id), f"/hits/{i}", item(hits[i], a)),
        update(surface_id(case_id), "/status", status(hits, done)),
    ]
