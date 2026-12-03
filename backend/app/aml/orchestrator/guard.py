"""Guardrails: surface ownership for agent UI, and server-side validation of host actions."""

import logging
import re
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
)

from app.common.a2ui import HTML_TAG, invalid

logger = logging.getLogger(__name__)


class Ownership:
    """owner[surfaceId] = agent, recorded on the first createSurface relayed for it."""

    def __init__(self):
        self.owners: dict[str, str] = {}

    def owner(self, surface_id: str) -> str | None:
        return self.owners.get(surface_id)

    def accept(
        self, agent: str, messages: list[dict], allowed_catalogs
    ) -> tuple[list[dict], list[dict]]:
        """(accepted messages, rejected as {"message", "reason"})."""
        accepted, rejected = [], []
        for m in messages:
            if reason := self.check(agent, m, allowed_catalogs):
                logger.warning("Rejected UI from %s: %s", agent, reason)
                rejected.append({"message": m, "reason": reason})
                continue
            body = surface_body(m)
            if "createSurface" in m:
                self.owners[body["surfaceId"]] = agent
            elif "deleteSurface" in m:
                self.owners.pop(body["surfaceId"], None)
            accepted.append(m)
        return accepted, rejected

    def check(self, agent: str, message: dict, allowed_catalogs) -> str | None:
        body = surface_body(message)
        surface_id = body.get("surfaceId") if body else None
        if not isinstance(surface_id, str):
            return "no surfaceId"
        if not surface_id.startswith(f"{agent}-"):
            return f"surface {surface_id} lacks the {agent}- prefix"
        # Only createSurface may claim a new id; everything else needs the sender to own it.
        owner = self.owners.get(surface_id)
        if owner != agent and not (owner is None and "createSurface" in message):
            return "not owner"
        return invalid(message, allowed_catalogs)


def surface_body(message: dict) -> dict | None:
    return next((v for k, v in message.items() if k != "version" and isinstance(v, dict)), None)


class ActionEnvelope(BaseModel):
    name: str
    surfaceId: str
    sourceComponentId: str
    timestamp: str
    context: dict
    catalogId: str | None = None


class CaseContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    caseId: str = Field(pattern=r"^CASE-\d{3}$")


class MarkContext(CaseContext):
    articleId: str = Field(pattern=r"^ART-\d{3}$")
    relevant: bool


class RetryContext(CaseContext):
    agent: str = Field(pattern=r"^[a-z_]+$")


class AdjudicationContext(CaseContext):
    hitId: str = Field(pattern=r"^(C|CP)-\d{3}:WL-\d{3}$")
    decision: Literal["true_match", "false_match", "needs_info"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


def no_html(text: str) -> str:
    """Markdown from the richText field: tag-like text is refused, a plain "<" is fine."""
    if re.search(HTML_TAG, text):
        raise ValueError("HTML tags are not allowed")
    return text


class DispositionContext(CaseContext):
    decision: Literal["escalate_to_sar", "close_no_concern", "request_more_info"]
    reason: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        AfterValidator(no_html),
    ]


class NodeContext(CaseContext):
    nodeId: str = Field(pattern=r"^(C|CP)-\d{3}$")  # added by the renderer on a node click


# Every action the workspace accepts: name -> (agent that handles it, schema of its context).
ACTION_CONTEXTS: dict[str, tuple[str, type[BaseModel]]] = {
    "flag_kyc_refresh": ("kyc", CaseContext),
    "mark_article": ("adverse_media", MarkContext),
    "retry_agent": ("orchestrator", RetryContext),
    "adjudicate_hit": ("screening", AdjudicationContext),
    "open_counterparty": ("orchestrator", NodeContext),
    "disposition": ("orchestrator", DispositionContext),
}


def parse_action(action: dict) -> dict:
    """The validated action (unknown envelope keys dropped); ValueError if it is not acceptable."""
    try:
        envelope = ActionEnvelope.model_validate(action, strict=True)
        if envelope.name not in ACTION_CONTEXTS:
            raise ValueError(f"unknown action {envelope.name!r}")
        context = ACTION_CONTEXTS[envelope.name][1].model_validate(envelope.context, strict=True)
    except ValidationError as e:
        raise ValueError(str(e)) from e
    if not envelope.surfaceId.endswith(f"-{context.caseId}"):
        raise ValueError(f"case {context.caseId} does not match surface {envelope.surfaceId}")
    return envelope.model_dump(exclude_none=True) | {"context": context.model_dump()}
