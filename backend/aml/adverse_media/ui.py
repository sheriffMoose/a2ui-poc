"""The adverse media panel (surface `adverse_media-<case>`), built with the v1.0 basic catalog."""

from a2ui.builder.v1_0 import (
    Action,
    ActionEvent,
    Button,
    Card,
    Column,
    DataBinding,
    Row,
    Text,
)
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.core.schema.v1_0 import CreateSurface, CreateSurfaceMessage

from aml.common.a2ui import update


def surface_id(case_id: str) -> str:
    return f"adverse_media-{case_id}"


def mark_label(mark: dict | None) -> str:
    if mark is None:
        return "Not reviewed"
    verdict = "relevant" if mark["relevant"] else "not relevant"
    return f"Marked {verdict} ({mark['marked_at']})"


def mark_update(case_id: str, article_id: str, mark: dict) -> dict:
    return update(surface_id(case_id), f"/marks/{article_id}", mark_label(mark))


def button(case_id: str, article_id: str, relevant: bool) -> Button:
    return Button(
        id=f"{'rel' if relevant else 'notrel'}_{article_id.replace('-', '_')}",
        child=Text(text="Relevant" if relevant else "Not relevant"),
        variant="primary" if relevant else "default",
        action=Action(
            event=ActionEvent(
                name="mark_article",
                context={"caseId": case_id, "articleId": article_id, "relevant": relevant},
            )
        ),
    )


def article(case_id: str, a: dict) -> Column:
    entity, name = a["matched"]
    terms = ", ".join(a["adverse_terms"]) or "none"
    return Column(
        children=[
            Text(text=f"### {a['title']}"),
            Text(text=f"{a['source']} · {a['date']}", variant="caption"),
            Text(text=a["body"]),
            Text(
                text=f"Matched **{entity}** to **{name}** ({a['match_score']:.0f}). Adverse terms:"
                f" {terms}. Relevance {a['relevance']}/100.",
            ),
            Text(text=DataBinding(path=f"/marks/{a['article_id']}"), variant="caption"),
            Row(
                children=[
                    button(case_id, a["article_id"], True),
                    button(case_id, a["article_id"], False),
                ]
            ),
        ]
    )


def panel(case_id: str, summary: str, articles: list[dict], marks: dict[str, dict]) -> dict:
    body = [article(case_id, a) for a in articles] or [Text(text="No articles found.")]
    root = Card(
        id="root",
        child=Column(
            children=[Text(text="## Adverse media"), Text(text=DataBinding(path="/summary")), *body]
        ),
    )
    message = CreateSurfaceMessage(
        create_surface=CreateSurface(
            surface_id=surface_id(case_id),
            catalog_id=BasicCatalog().catalog_id,
            components=root.flatten(),
            data_model={
                "summary": summary,
                "marks": {
                    a["article_id"]: mark_label(marks.get(a["article_id"])) for a in articles
                },
            },
        )
    )
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)
