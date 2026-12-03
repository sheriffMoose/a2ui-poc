"""A2UI over A2A: DataParts carrying arrays of A2UI v1.0 messages, and outbound validation."""

import logging
from collections.abc import Iterable

from a2a.helpers.proto_helpers import new_data_part
from a2a.types import Part
from a2ui.a2a import A2UI_MIME_TYPE
from a2ui.utils import validate_payload
from google.protobuf.json_format import MessageToDict

logger = logging.getLogger(__name__)
# Markdown from the browser is never HTML: refuse tag-like text; a plain "<" (less-than) is fine.
HTML_TAG = r"<[a-zA-Z/!]"


def a2ui_part(messages: list[dict]) -> Part:
    # The v1.0 A2A extension spec wants `data` to be an array (create_a2ui_part takes one message).
    part = new_data_part(messages, media_type=A2UI_MIME_TYPE)
    part.metadata.update({"mimeType": A2UI_MIME_TYPE})
    return part


def messages_from(parts: Iterable[Part]) -> list[dict]:
    """A2UI messages in the parts' A2UI DataParts; each part's data is an array or one object."""
    out = []
    for p in parts:
        if not p.HasField("data") or dict(p.metadata.items()).get("mimeType") != A2UI_MIME_TYPE:
            continue
        data = MessageToDict(p.data)
        out += [m for m in (data if isinstance(data, list) else [data]) if isinstance(m, dict)]
    return out


def update(surface_id: str, path: str, value) -> dict:
    return {
        "version": "1.0",
        "updateDataModel": {"surfaceId": surface_id, "path": path, "value": value},
    }


def invalid(message: dict, catalogs) -> str | None:
    """Why `message` is not valid A2UI v1.0 for `catalogs`, or None."""
    try:
        validate_payload(list(catalogs), [message])
        return None
    except Exception as e:  # noqa: BLE001 - whatever fails validation is invalid (rogue input)
        return str(e)


def validate(messages: list[dict], catalogs) -> list[dict]:
    """The valid messages; invalid ones are dropped and logged."""
    valid = []
    for m in messages:
        if reason := invalid(m, catalogs):
            logger.error("Dropping an invalid A2UI message: %s", reason)
        else:
            valid.append(m)
    return valid
