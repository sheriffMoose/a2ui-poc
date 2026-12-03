"""Orchestrator-owned surfaces, built deterministically with the v1.0 basic catalog."""

from a2ui.builder.v1_0 import Card, Column, DataBinding, Text
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.core.schema.v1_0 import CreateSurface, CreateSurfaceMessage


def summary(case: dict, text: str) -> dict:
    """`orchestrator-summary-<case>`: title, subject and the LLM-written summary."""
    root = Card(
        id="root",
        child=Column(
            children=[
                Text(text=f"# {case['title']}"),
                Text(text=f"{case['case_id']} · subject {case['subject']}", variant="caption"),
                Text(text=DataBinding(path="/summary")),
            ]
        ),
    )
    message = CreateSurfaceMessage(
        create_surface=CreateSurface(
            surface_id=f"orchestrator-summary-{case['case_id']}",
            catalog_id=BasicCatalog().catalog_id,
            components=root.flatten(),
            data_model={"summary": text},
        )
    )
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)
