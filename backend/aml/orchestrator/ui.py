"""Orchestrator-owned surfaces, built deterministically with the v1.0 basic catalog."""

from a2ui.builder.v1_0 import Action, ActionEvent, Button, Card, Column, DataBinding, Text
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


def error_id(agent: str, case_id: str) -> str:
    return f"orchestrator-error-{agent}-{case_id}"


def error_card(agent: str, case_id: str, reason: str) -> dict:
    """`orchestrator-error-<agent>-<case>`: the agent's panel failed; Retry re-calls only it."""
    root = Card(
        id="root",
        child=Column(
            children=[
                Text(text=f"## {agent.replace('_', ' ').capitalize()} unavailable"),
                Text(text=DataBinding(path="/reason")),
                Button(
                    id="retry_btn",
                    child=Text(text="Retry"),
                    variant="primary",
                    action=Action(
                        event=ActionEvent(
                            name="retry_agent", context={"caseId": case_id, "agent": agent}
                        )
                    ),
                ),
            ]
        ),
    )
    message = CreateSurfaceMessage(
        create_surface=CreateSurface(
            surface_id=error_id(agent, case_id),
            catalog_id=BasicCatalog().catalog_id,
            components=root.flatten(),
            data_model={"reason": reason},
        )
    )
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)


def delete(surface_id: str) -> dict:
    return {"version": "1.0", "deleteSurface": {"surfaceId": surface_id}}
