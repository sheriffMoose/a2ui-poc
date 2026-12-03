"""Checks each sentence of a section against the case data (the spec's evidence rule)."""

import re

ID = re.compile(r"\[(TXN-\d{6}|KYC-S\d{3})\]")
AMOUNT = re.compile(r"\$([\d,]+(?:\.\d{2})?)")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
COUNT = re.compile(r"\b(\d+) (?:deposits|transfers|wires|transactions)\b")


def validate(text: str, case: dict) -> list[dict]:
    txns = {t["txn_id"]: t for t in case["transactions"]}
    kyc_ids = {s["kyc_id"] for s in case["subjects"]}
    if not text.strip():  # e.g. a live model that returned nothing: never "Supported"
        return [{"sentence": "", "supported": False, "reason": "empty draft"}]
    sentences = [s for s in re.split(r"(?<=\.)\s+", text.strip()) if s]
    claims = []
    for sentence in sentences:
        reason = check(sentence, txns, kyc_ids)
        claims.append({"sentence": sentence, "supported": not reason, "reason": reason})
    return claims


def check(sentence: str, txns: dict, kyc_ids: set) -> str:
    ids = list(dict.fromkeys(ID.findall(sentence)))
    unknown = [i for i in ids if i not in txns and i not in kyc_ids]
    if unknown:
        return f"unknown id {unknown[0]}"
    amounts = [float(a.replace(",", "")) for a in AMOUNT.findall(sentence)]
    dates = DATE.findall(sentence)
    counts = [int(c) for c in COUNT.findall(sentence)]
    if not ids and (amounts or dates or counts):
        return "no citation"
    cited = [txns[i] for i in ids if i in txns]
    allowed = [t["amount"] for t in cited] + [sum(t["amount"] for t in cited)]
    if any(all(abs(a - x) > 0.01 for x in allowed) for a in amounts):
        return "amount mismatch"
    # Range endpoints (min/max of cited dates) are themselves cited dates, so one set covers both.
    if any(d not in {t["date"] for t in cited} for d in dates):
        return "date mismatch"
    if any(c != len(cited) for c in counts):
        return "count mismatch"
    return ""
