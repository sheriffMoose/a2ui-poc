"""The AML catalog (one custom component, CounterpartyNetwork) and its hand-written Pydantic
builder; the a2ui_cli codegen is Dart-only (DECISIONS §4)."""

import json
from pathlib import Path
from typing import Literal

from a2ui.builder.v1_0 import Action, ComponentBuilderNode, DynamicValue
from a2ui.core import Catalog
from pydantic import Field

AML_CATALOG = Catalog.from_json(
    json.loads(Path(__file__).with_name("aml_catalog.json").read_text(encoding="utf-8"))
)
AML_ID = AML_CATALOG.catalog_id


class CounterpartyNetwork(ComponentBuilderNode, catalog_id=AML_ID):
    """Serializes with "@catalogId": AML_ID, so it mixes into a basic-catalog surface."""

    component: Literal["CounterpartyNetwork"] = "CounterpartyNetwork"
    nodes: DynamicValue
    edges: DynamicValue
    on_node_click: Action | None = Field(default=None, alias="onNodeClick")
