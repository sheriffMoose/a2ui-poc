"""Builds the A2UI v1.0 SAR-review surface deterministically (the LLM never picks components)."""

from a2ui.builder.v1_0 import (
    Action,
    ActionEvent,
    Button,
    Card,
    CheckRule,
    Column,
    DataBinding,
    DynamicChildList,
    FormatString,
    Icon,
    List,
    Modal,
    Row,
    Text,
)
from a2ui.builder.v1_0.catalogs.basic import Numeric, Required, TextField
from a2ui.core.schema.v1_0 import CreateSurface, CreateSurfaceMessage

from sar.store import SECTION_KEYS

CATALOG_ID = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"
TOTAL_SECTIONS = len(SECTION_KEYS)


def surface_id(case_id: str) -> str:
    return f"sar-{case_id}"


def progress(sections: list[dict]) -> dict:
    approved = sum(1 for s in sections if s.get("status") == "approved")
    return {
        "approved": approved,
        "total": TOTAL_SECTIONS,
        "label": f"{approved} / {TOTAL_SECTIONS} sections approved",
    }


def update(case_id: str, path: str, value) -> dict:
    return {
        "version": "1.0",
        "updateDataModel": {"surfaceId": surface_id(case_id), "path": path, "value": value},
    }


def section_updates(
    case_id: str, index: int, section: dict, progress: dict, audit_row: dict, audit_index: int
) -> list[dict]:
    return [
        update(case_id, f"/sections/{index}", section),
        update(case_id, "/progress", progress),
        update(case_id, f"/audit/{audit_index}", audit_item(audit_row)),
    ]


def status_icon(section: dict) -> str:
    """The section's status as a basic-catalog Icon name (the frontend picks symbol and colour)."""
    if section.get("status") == "approved":
        return "check"
    if section.get("status") == "rejected":
        return "close"
    return "error" if section.get("unsupportedCount") else "info"


def audit_item(row: dict) -> dict:
    """An audit row plus its display fields: `time` (HH:MM:SS of the UTC ts) and `hasDiff`."""
    return row | {"time": row["ts"][11:19], "hasDiff": bool(row.get("diff"))}


def label(icon: str, text) -> Row:
    """Icon + text, as a button's or modal trigger's child."""
    return Row(align="center", children=[Icon(name=icon), Text(text=text)])


# Opens or closes a modal only: a local, side-effect-free call, so nothing reaches the server.
LOCAL_ONLY = Action(function_call=FormatString(value=""))


def input_modal(
    case_id: str, name: str, icon: str, trigger: str, field: TextField, save: str, **context
) -> Modal:
    """A trigger button opening `field` with Save (sends `name`) and Cancel (restores the field)."""
    ctx = {"caseId": case_id, "sectionKey": DataBinding(path="key")} | context
    path = field.value.path
    # Regenerate and reject need input: Save stays disabled while it is empty.
    checks = (
        [CheckRule(condition=Required(value=DataBinding(path=path)), message="Required.")]
        if name != "edit_save"
        else None
    )
    return Modal(
        trigger=label(icon, trigger),
        content=Column(
            children=[
                Text(text=FormatString(value=f"### {trigger} ${{title}}")),
                field,
                Row(
                    justify="end",
                    children=[
                        Button(
                            id=f"{name}_cancel",
                            child=Text(text="Cancel"),
                            variant="borderless",
                            action=LOCAL_ONLY,
                            extensions={"modalAction": "cancel"},
                        ),
                        Button(
                            id=f"{name}_btn",
                            child=Text(text=save),
                            variant="primary",
                            checks=checks,
                            action=Action(event=ActionEvent(name=name, context=ctx)),
                            extensions={"modalAction": "save"},
                        ),
                    ],
                ),
            ]
        ),
    )


def create_surface(
    case: dict, summary: dict, sections: list[dict], audit: list[dict], assembled_md: str = ""
) -> dict:
    case_id = case["case_id"]
    case_data = {
        "subject": case["subjects"][0]["name"],
        "typology": case["typology"],
        "alertIds": [a["alert_id"] for a in case["alerts"]],
        "totalSuspicious": summary["total_suspicious"],
        "dateRange": f"{summary['date_from']} to {summary['date_to']}",
    }
    header = Card(
        id="header",
        child=Column(
            children=[
                Text(text=f"# {case_data['subject']}"),
                Row(
                    children=[
                        Text(text=f"Typology: **{case_data['typology']}**", variant="caption"),
                        Text(text=f"Alerts: {', '.join(case_data['alertIds'])}", variant="caption"),
                        Text(
                            text=f"Total suspicious: USD {case_data['totalSuspicious']:,.2f}",
                            variant="caption",
                        ),
                        Text(text=f"Period: {case_data['dateRange']}", variant="caption"),
                    ]
                ),
            ]
        ),
    )
    # Templates: paths without a leading "/" resolve against the current /sections or /audit item.
    chip = Button(
        id="evidence_chip",
        child=label("payment", DataBinding(path="id")),
        variant="borderless",
        extensions={"chip": True},
        action=Action(
            event=ActionEvent(
                name="show_evidence",
                context={
                    "caseId": case_id,
                    "sectionKey": DataBinding(path="section"),
                    "evidenceId": DataBinding(path="id"),
                },
            )
        ),
    )
    approve = Button(
        id="approve_btn",
        child=label("check", "Approve"),
        variant="primary",
        # Disabled while any claim is unsupported; the server re-checks.
        checks=[
            CheckRule(
                condition=Numeric(value=DataBinding(path="unsupportedCount"), max=0),
                message="Fix the unsupported claims before approving.",
            )
        ],
        action=Action(
            event=ActionEvent(
                name="approve",
                context={
                    "caseId": case_id,
                    "sectionKey": DataBinding(path="key"),
                    # The server refuses an approve over unsaved edits.
                    "draftText": DataBinding(path="draftText"),
                },
            )
        ),
    )
    section_card = Card(
        id="section_card",
        child=Column(
            children=[
                Row(
                    align="center",
                    children=[
                        Text(text=FormatString(value="## ${title}"), weight=1),
                        Icon(name=DataBinding(path="statusIcon")),
                        Text(text=DataBinding(path="validationLabel"), variant="caption"),
                        Text(text=DataBinding(path="status"), variant="caption"),
                    ]
                ),
                Text(text=DataBinding(path="text")),
                # A chip click opens the modal and sends show_evidence to fill selectedEvidence.
                Modal(
                    trigger=Row(children=DynamicChildList(path="citations", template=chip)),
                    content=Text(text=DataBinding(path="selectedEvidence/details")),
                ),
                # Approve last: its validation message shows under it without pushing the others.
                Row(
                    align="start",
                    children=[
                        input_modal(
                            case_id, "edit_save", "edit", "Edit",
                            TextField(id="edit_field", label="Section text",
                                      value=DataBinding(path="draftText"), variant="longText"),
                            "Save edit", text=DataBinding(path="draftText"),
                        ),
                        input_modal(
                            case_id, "regenerate", "refresh", "Regenerate",
                            TextField(id="instruction_field", label="Instruction",
                                      value=DataBinding(path="instruction")),
                            "Regenerate section", instruction=DataBinding(path="instruction"),
                        ),
                        input_modal(
                            case_id, "reject", "close", "Reject",
                            TextField(id="reason_field", label="Reason",
                                      value=DataBinding(path="reason")),
                            "Reject section", reason=DataBinding(path="reason"),
                        ),
                        approve,
                    ]
                ),
            ]
        ),
    )  # fmt: skip
    progress_card = Card(
        id="progress_card",
        child=Column(
            children=[
                Text(
                    id="progress_text",
                    text=DataBinding(path="/progress/label"),
                    extensions={"progressBar": True},
                ),
                Button(
                    id="assemble_btn",
                    child=label("check", "Assemble SAR"),
                    variant="primary",
                    # Enabled only when every section is approved; the server re-checks.
                    checks=[
                        CheckRule(
                            condition=Numeric(
                                value=DataBinding(path="/progress/approved"), min=TOTAL_SECTIONS
                            ),
                            message=f"Approve all {TOTAL_SECTIONS} sections first.",
                        )
                    ],
                    action=Action(event=ActionEvent(name="assemble", context={"caseId": case_id})),
                ),
            ]
        ),
    )
    audit_row = Row(
        id="audit_row",
        align="start",
        children=[
            Text(text=DataBinding(path="time"), variant="caption"),
            Column(
                weight=1,
                children=[
                    Text(text=FormatString(value="**${action}** ${section}")),
                    # Rejections and blocks carry the reason here.
                    Text(
                        text=DataBinding(path="note"),
                        variant="caption",
                        extensions={"hideWhenEmpty": True},
                    ),
                ],
            ),
            Modal(
                trigger=Button(
                    id="diff_btn",
                    child=label("visibility", "Diff"),
                    variant="borderless",
                    checks=[CheckRule(condition=DataBinding(path="hasDiff"), message="No diff.")],
                    action=LOCAL_ONLY,
                    extensions={"hideWhenDisabled": True},
                ),
                content=Column(
                    children=[
                        Text(text=FormatString(value="### Diff – ${section}")),
                        Text(text=FormatString(value="```diff\n${diff}\n```")),
                    ]
                ),
            ),
        ],
    )
    audit_card = Card(
        id="audit_panel",
        child=Column(
            children=[
                Text(text="## Audit log"),
                List(children=DynamicChildList(path="/audit", template=audit_row)),
            ]
        ),
    )
    # Hidden until assembled: the Text renders as its own card (R5).
    narrative = Text(
        id="assembled_text",
        text=DataBinding(path="/assembled/markdown"),
        extensions={"hideWhenEmpty": True, "card": True},
    )
    root = Row(
        id="root",
        align="start",
        children=[
            Column(
                id="main",
                weight=3,
                children=[
                    header,
                    List(children=DynamicChildList(path="/sections", template=section_card)),
                    narrative,
                ],
            ),
            Column(
                id="rail",
                weight=1,
                extensions={"layout": "rail"},
                children=[progress_card, audit_card],
            ),
        ],
    )
    message = CreateSurfaceMessage(
        create_surface=CreateSurface(
            surface_id=surface_id(case_id),
            catalog_id=CATALOG_ID,
            components=root.flatten(),
            data_model={
                "case": case_data,
                "progress": progress(sections),
                "sections": [s | {"statusIcon": status_icon(s)} for s in sections],
                "audit": [audit_item(r) for r in audit],
                "assembled": {"markdown": assembled_md},
            },
        )
    )
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)
