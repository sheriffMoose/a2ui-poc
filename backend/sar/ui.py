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
    List,
    Modal,
    Row,
    Text,
)
from a2ui.builder.v1_0.catalogs.basic import Numeric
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
        update(case_id, f"/audit/{audit_index}", audit_row),
    ]


def create_surface(case: dict, summary: dict, sections: list[dict], audit: list[dict]) -> dict:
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
                        Text(text=f"Typology: {case_data['typology']}"),
                        Text(text=f"Alerts: {', '.join(case_data['alertIds'])}"),
                        Text(text=f"Total suspicious: USD {case_data['totalSuspicious']:,.2f}"),
                        Text(text=f"Period: {case_data['dateRange']}"),
                    ]
                ),
                Text(text=DataBinding(path="/progress/label"), variant="caption"),
            ]
        ),
    )
    # Templates: paths without a leading "/" resolve against the current /sections or /audit item.
    chip = Button(
        id="evidence_chip",
        child=Text(text=DataBinding(path="id")),
        variant="borderless",
        action=Action(
            event=ActionEvent(
                name="show_evidence",
                context={
                    "caseId": case["case_id"],
                    "sectionKey": DataBinding(path="section"),
                    "evidenceId": DataBinding(path="id"),
                },
            )
        ),
    )
    section_card = Card(
        id="section_card",
        child=Column(
            children=[
                Text(text=FormatString(value="## ${title}")),
                Text(text=DataBinding(path="text")),
                # A chip click opens the modal and sends show_evidence to fill selectedEvidence.
                Modal(
                    trigger=Row(children=DynamicChildList(path="citations", template=chip)),
                    content=Text(text=DataBinding(path="selectedEvidence/details")),
                ),
                Text(text=DataBinding(path="validationLabel"), variant="caption"),
                Text(text=DataBinding(path="status"), variant="caption"),
                Row(
                    children=[
                        Button(
                            id="approve_btn",
                            child=Text(text="Approve"),
                            variant="primary",
                            # Disabled while any claim is unsupported; the server re-checks.
                            checks=[
                                CheckRule(
                                    condition=Numeric(
                                        value=DataBinding(path="unsupportedCount"), max=0
                                    ),
                                    message="Fix the unsupported claims before approving.",
                                )
                            ],
                            action=Action(
                                event=ActionEvent(
                                    name="approve",
                                    context={
                                        "caseId": case["case_id"],
                                        "sectionKey": DataBinding(path="key"),
                                    },
                                )
                            ),
                        )
                    ]
                ),
            ]
        ),
    )
    audit_panel = Card(
        id="audit_panel",
        child=Column(
            children=[
                Text(text="## Audit log"),
                List(
                    children=DynamicChildList(
                        path="/audit",
                        template=Text(
                            id="audit_row",
                            text=FormatString(value="${ts} ${user} ${action} ${section}"),
                            variant="caption",
                        ),
                    )
                ),
            ]
        ),
    )
    root = Column(
        id="root",
        children=[
            header,
            List(children=DynamicChildList(path="/sections", template=section_card)),
            audit_panel,
        ],
    )
    message = CreateSurfaceMessage(
        create_surface=CreateSurface(
            surface_id=surface_id(case["case_id"]),
            catalog_id=CATALOG_ID,
            components=root.flatten(),
            data_model={
                "case": case_data,
                "progress": progress(sections),
                "sections": sections,
                "audit": audit,
            },
        )
    )
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)
