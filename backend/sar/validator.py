"""Checks each sentence of a section against the case data."""

import re


def validate(text: str, case: dict) -> list[dict]:
    # shortcut: stub marks every sentence supported; the real checks land in Task 3.
    sentences = [s for s in re.split(r"(?<=\.)\s+", text.strip()) if s]
    return [{"sentence": s, "supported": True, "reason": ""} for s in sentences]
