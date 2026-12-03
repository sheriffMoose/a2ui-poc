"""Builds the A2UI v1.0 SAR-review surface deterministically (the LLM never picks components)."""

from a2ui.builder.v1_0 import Card, Column, DataBinding, Row, Text
from a2ui.core.schema.v1_0 import CreateSurface, CreateSurfaceMessage

CATALOG_ID = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"
TOTAL_SECTIONS = 7


def surface_id(case_id: str) -> str:
    return f"sar-{case_id}"


def progress(sections: list[dict]) -> dict:
    approved = sum(1 for s in sections if s.get("status") == "approved")
    return {
        "approved": approved,
        "total": TOTAL_SECTIONS,
        "label": f"{approved} / {TOTAL_SECTIONS} sections approved",
    }


def create_surface(case: dict, summary: dict, sections: list[dict]) -> dict:
    case_data = {
        "subject": case["subjects"][0]["name"],
        "typology": case["typology"],
        "alertIds": [a["alert_id"] for a in case["alerts"]],
        "totalSuspicious": summary["total_suspicious"],
        "dateRange": f"{summary['date_from']} to {summary['date_to']}",
    }
    header = Card(
        id="root",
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
    message = CreateSurfaceMessage(
        create_surface=CreateSurface(
            surface_id=surface_id(case["case_id"]),
            catalog_id=CATALOG_ID,
            components=header.flatten(),
            data_model={
                "case": case_data,
                "progress": progress(sections),
                "sections": sections,
                "audit": [],
            },
        )
    )
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)
