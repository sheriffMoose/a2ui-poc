"""Canned SAR drafts for LLM_MODE=mock, built from the seed so every figure matches the data.

CASE-001 `what` deliberately overstates the deposit total (demo step 2); its REGENERATED
version ("only use cited deposits") is fully supported (demo step 3).
"""

import json
from collections import defaultdict
from datetime import date

from app.sar.seed import SEED_PATH


def money(x: float) -> str:
    return f"${x:,.2f}"


def cite(txns: list[dict]) -> str:
    return " ".join(f"[{t['txn_id']}]" for t in txns)


def total(txns: list[dict]) -> float:
    return round(sum(t["amount"] for t in txns), 2)


def amounts(txns: list[dict], noun: str) -> str:
    """'3 deposits totalling $X' or '1 deposit of $X' (noun is plural)."""
    if len(txns) == 1:
        return f"1 {noun[:-1]} of {money(txns[0]['amount'])}"
    return f"{len(txns)} {noun} totalling {money(total(txns))}"


def grouped(txns: list[dict], key) -> dict[str, list[dict]]:
    groups = defaultdict(list)
    for t in txns:
        groups[key(t)].append(t)
    return dict(sorted(groups.items(), key=lambda kv: -len(kv[1])))


# Per typology: the suspicious inbound (I) and outbound (O) legs, and how to name them.
PATTERNS = {
    "structuring": (
        lambda t: t["type"] == "cash_deposit",
        lambda t: False,
        "deposits",
        "deposits in cash",
        "structuring cash deposits to avoid currency transaction reporting",
    ),
    "rapid_movement": (
        lambda t: t["type"] == "wire" and t["direction"] == "in" and t["amount"] >= 10000,
        lambda t: t["type"] == "wire" and t["direction"] == "out" and t["amount"] >= 10000,
        "wires",
        "wires",
        "rapid movement of funds with no apparent business purpose",
    ),
    "funnel": (
        lambda t: t["direction"] == "in" and t["counterparty"].startswith("Individual "),
        lambda t: t["type"] == "wire" and t["direction"] == "out" and t["amount"] >= 10000,
        "transfers",
        "transfers",
        "funnel account activity",
    ),
}


def drafts(case: dict, overstate: float = 0.0) -> dict[str, str]:
    s, txns = case["subjects"][0], case["transactions"]
    kyc, acct = f"[{s['kyc_id']}]", case["accounts"][0]["account_id"]
    is_in, is_out, noun, phrase, label = PATTERNS[case["typology"]]
    ins, outs = [t for t in txns if is_in(t)], [t for t in txns if is_out(t)]
    first, last = ins[0], ins[-1]
    big = max(ins, key=lambda t: t["amount"])
    span = f"Between {first['date']} and {last['date']}"
    received = f"{len(ins)} {phrase} totalling {money(total(ins))} {cite(ins)}"
    sent = f"{len(outs)} wires totalling {money(total(outs))} {cite(outs)}" if outs else ""

    who = (
        f"The subject is {s['name']} ({s['occupation']}), whose expected activity is "
        f'"{s["expected_activity"]}" {kyc}. '
        f"The subject holds account {acct}, which carried the first reviewed transaction on "
        f"{txns[0]['date']} [{txns[0]['txn_id']}]."
    )

    what = (
        f"{span}, account {acct} received {len(ins)} {phrase} totalling "
        f"{money(total(ins) + overstate)} {cite(ins)}. "
        + (f"Over the same period the account sent out {sent}. " if outs else "")
        + f"The largest single {noun[:-1]} was {money(big['amount'])} on {big['date']} "
        f"[{big['txn_id']}]."
    )

    months = grouped(ins, lambda t: t["date"][:7])
    when = (
        f"The activity began on {first['date']} [{first['txn_id']}] and the most recent item "
        f"was on {last['date']} [{last['txn_id']}]. "
        + " ".join(
            f"In {date.fromisoformat(m + '-01'):%B %Y} the account received "
            f"{amounts(g, noun)} {cite(g)}."
            for m, g in sorted(months.items())
        )
        + " The pattern continued without a break until the alerts were raised."
    )

    where = (
        f"All reviewed activity ran through account {acct}, starting on {txns[0]['date']} "
        f"[{txns[0]['txn_id']}]. "
    )
    if case["typology"] == "structuring":
        branches = grouped(ins, lambda t: t["branch"])
        where += f"The {noun} were spread across {len(branches)} branches. " + " ".join(
            f"At the {b} branch the subject made {amounts(g, noun)} {cite(g)}."
            for b, g in branches.items()
        )
    else:
        people = {t["counterparty"] for t in ins}
        where += (
            f"Inbound funds came from {len(people)} different counterparties {cite(ins)}. "
            if case["typology"] == "funnel"
            else ""
        ) + " ".join(
            f"The account sent {amounts(g, 'wires')} to {cp} {cite(g)}."
            for cp, g in grouped(outs, lambda t: t["counterparty"]).items()
        )

    why = (
        f"The KYC profile lists the subject's occupation as {s['occupation'].lower()}, "
        f'with expected activity of "{s["expected_activity"]}" {kyc}. '
        f"Instead the account received {received}, far above that profile. "
        + {
            "structuring": "Every deposit stayed just under the USD 10,000 reporting threshold "
            "and the deposits rotated between branches, which are recognised structuring "
            "indicators.",
            "rapid_movement": "Almost every inbound wire left the account again within two days, "
            "so the account acted as a pass-through rather than an operating account.",
            "funnel": "Many unrelated individuals paid in small amounts that were then "
            "consolidated and sent out in a few large wires, which matches a funnel account.",
        }[case["typology"]]
    )

    if case["typology"] == "rapid_movement":
        examples = " ".join(
            f"On {i['date']} the account received {money(i['amount'])} from {i['counterparty']} "
            f"[{i['txn_id']}], and on {o['date']} it sent {money(o['amount'])} to "
            f"{o['counterparty']} [{o['txn_id']}]."
            for i, o in list(zip(ins, outs))[:2]
        )
        how = (
            f"{examples} Each outbound wire was slightly smaller than the inbound wire before "
            "it, which suggests a fee was kept for passing the funds on."
        )
    elif case["typology"] == "funnel":
        a, b, o = ins[0], ins[1], outs[0]
        how = (
            f"For example, {a['counterparty']} sent {money(a['amount'])} on {a['date']} "
            f"[{a['txn_id']}] and {b['counterparty']} sent {money(b['amount'])} on {b['date']} "
            f"[{b['txn_id']}]. On {o['date']} the account wired {money(o['amount'])} to "
            f"{o['counterparty']} [{o['txn_id']}]. "
            "No business reason links these individuals to the subject."
        )
    else:
        a, b = ins[0], ins[1]
        how = (
            f"On {a['date']} the subject deposited {money(a['amount'])} in cash at the "
            f"{a['branch']} branch [{a['txn_id']}], and on {b['date']} deposited "
            f"{money(b['amount'])} at the {b['branch']} branch [{b['txn_id']}]. "
            "Using different branches kept each visit small and less likely to be noticed."
        )

    summary = (
        f"The subject, {s['name']}, has a stated profile of {s['occupation'].lower()} with "
        f'"{s["expected_activity"]}" {kyc}. '
        f"{span}, account {acct} received {received}. "
        + (f"It sent out {sent}. " if outs else "")
        + f"The bank recommends filing a SAR for suspected {label}."
    )
    return {
        "who": who,
        "what": what,
        "when": when,
        "where": where,
        "why": why,
        "how": how,
        "summary": summary,
    }


CASES = {c["case_id"]: c for c in json.loads(SEED_PATH.read_text(encoding="utf-8"))["cases"]}
MOCK = {cid: drafts(c) for cid, c in CASES.items()}
REGENERATED = {
    "CASE-001": {
        "what": MOCK["CASE-001"]["what"].replace(
            "Between", "Counting only the cited deposits, between", 1
        )
    }
}
# Demo step 2: CASE-001 `what` adds an uncited inbound transfer to the cash-deposit total.
_extra = next(
    t
    for t in CASES["CASE-001"]["transactions"]
    if (t["type"], t["direction"]) == ("transfer", "in")
)
MOCK["CASE-001"]["what"] = drafts(CASES["CASE-001"], overstate=_extra["amount"])["what"]
