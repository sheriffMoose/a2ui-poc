"""`orchestrator-network-<case>`: the CounterpartyNetwork (AML catalog) mixed into a basic surface,
plus a transactions table that a node click (`open_counterparty`) fills."""

from a2ui.builder.v1_0 import (
    Action,
    ActionEvent,
    Card,
    Column,
    DataBinding,
    DynamicChildList,
    List,
    Row,
    Text,
)
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.core.schema.v1_0 import CreateSurface, CreateSurfaceMessage

from app.aml.catalog.builder import CounterpartyNetwork
from app.common import db
from app.common.a2ui import update

# No risk score on counterparties in the seed: cash-like businesses are medium, the rest low;
# screening hits override both (red).
MEDIUM_TYPES = {"exchange", "money_service_business"}


def surface_id(case_id: str) -> str:
    return f"orchestrator-network-{case_id}"


def get_counterparties(case_id: str, hit_names: list[str]) -> dict:
    """{nodes, edges}: the subject at the center, one edge per counterparty with its totals."""
    conn = db.get()
    subject = conn.execute(
        "SELECT customer_id, name, risk_rating FROM customers JOIN cases ON subject_id ="
        " customer_id WHERE case_id = ?",
        (case_id,),
    ).fetchone()
    rows = conn.execute(
        "SELECT c.counterparty_id, c.name, c.type, COUNT(t.txn_id) AS n,"
        " COALESCE(SUM(t.amount), 0) AS total FROM counterparties c LEFT JOIN transactions t"
        " ON t.counterparty_id = c.counterparty_id WHERE c.case_id = ?"
        " GROUP BY c.counterparty_id ORDER BY c.counterparty_id",
        (case_id,),
    ).fetchall()
    nodes = [
        {
            "id": subject["customer_id"],
            "label": subject["name"],
            "type": "subject",
            "riskLevel": subject["risk_rating"],
        }
    ]
    edges = []
    for r in rows:
        risk = "hit" if r["name"] in hit_names else "medium" if r["type"] in MEDIUM_TYPES else "low"
        nodes.append({"id": r["counterparty_id"], "label": r["name"], "type": r["type"],
                      "riskLevel": risk})  # fmt: skip
        edges.append({"source": subject["customer_id"], "target": r["counterparty_id"],
                      "totalAmount": round(r["total"], 2), "txnCount": r["n"]})  # fmt: skip
    return {"nodes": nodes, "edges": edges}


def transactions(case_id: str, node_id: str) -> dict | None:
    """{title, rows} for a node of this case (the subject: every transaction), else None."""
    conn = db.get()
    if party := conn.execute(
        "SELECT name FROM counterparties WHERE counterparty_id = ? AND case_id = ?",
        (node_id, case_id),
    ).fetchone():
        where, args = "counterparty_id = ?", (node_id,)
    elif party := conn.execute(
        "SELECT name FROM customers JOIN cases ON subject_id = customer_id"
        " WHERE customer_id = ? AND case_id = ?",
        (node_id, case_id),
    ).fetchone():
        where, args = "case_id = ?", (case_id,)
    else:
        return None
    txns = conn.execute(
        f"SELECT date, amount, currency, direction FROM transactions WHERE {where} ORDER BY date",
        args,
    ).fetchall()
    rows = [
        {
            "date": t["date"],
            "amount": t["amount"],
            "direction": t["direction"],
            "shown": f"{t['amount']:,.2f} {t['currency']}",
        }
        for t in txns
    ]
    return {"title": f"Transactions with {party['name']} ({len(rows)})", "rows": rows}


def drilldown(case_id: str, node_id: str) -> list[dict] | None:
    if (value := transactions(case_id, node_id)) is None:
        return None
    return [update(surface_id(case_id), "/drilldown", value)]


def surface(case_id: str, graph: dict, screening_ok: bool) -> dict:
    legend = (
        "Red: screening hit · amber: medium · green: low risk. Click a node for its transactions."
        if screening_ok
        else "Screening status unavailable: hits are not highlighted."
    )
    row = Row(
        children=[
            Text(text=DataBinding(path="date")),
            Text(text=DataBinding(path="direction")),
            Text(text=DataBinding(path="shown")),
        ],
        justify="spaceBetween",
    )
    root = Card(
        id="root",
        child=Column(
            children=[
                Text(text="## Counterparty network"),
                Text(text=legend, variant="caption"),
                CounterpartyNetwork(
                    id="network",
                    nodes=DataBinding(path="/network/nodes"),
                    edges=DataBinding(path="/network/edges"),
                    on_node_click=Action(
                        event=ActionEvent(name="open_counterparty", context={"caseId": case_id})
                    ),
                ),
                Text(text=DataBinding(path="/drilldown/title")),
                List(children=DynamicChildList(path="/drilldown/rows", template=row)),
            ]
        ),
    )
    message = CreateSurfaceMessage(
        create_surface=CreateSurface(
            surface_id=surface_id(case_id),
            catalog_id=BasicCatalog().catalog_id,
            components=root.flatten(),
            data_model={"network": graph, "drilldown": {"title": "", "rows": []}},
        )
    )
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)
