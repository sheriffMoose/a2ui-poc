"""Synthetic AML cases (SYNTHETIC DATA – POC). Run `uv run python -m sar.seed` to write cases.json."""

import json
import random
from datetime import date, timedelta
from pathlib import Path

SEED_PATH = Path(__file__).resolve().parent.parent / "data" / "seed" / "cases.json"

NAMES = ["Dana Whitfield", "Marco Ilves", "Priya Ramaswamy", "Tomas Brennick", "Leila Okafor"]
OCCUPATIONS = [
    "Restaurant owner",
    "Import/export consultant",
    "Used car dealer",
    "Freelance designer",
]
BRANCHES = ["Downtown", "Harbor", "Northgate", "Riverside", "Westfield"]
COUNTERPARTIES = [
    "Acme Supplies LLC",
    "Blue Fin Trading Ltd",
    "Cobalt Holdings SA",
    "Delta Freight Co",
    "Evergreen Imports",
    "Falcon Ventures FZE",
    "Granite Logistics",
    "Harbor Light Realty",
]


def _case(rng, n, typology, start):
    sid = f"S{n:03d}"
    acct = f"ACCT-{n:03d}-{rng.randint(1000, 9999)}"
    home = rng.choice(BRANCHES)
    txns = []

    def add(day, amount, direction, type_, counterparty, branch=home):
        txns.append(
            {
                "date": (start + timedelta(days=day)).isoformat(),
                "amount": round(amount, 2),
                "currency": "USD",
                "direction": direction,
                "type": type_,
                "account_id": acct,
                "counterparty": counterparty,
                "branch": branch,
            }
        )

    # Ordinary background activity for every case.
    for _ in range(rng.randint(20, 30)):
        direction = rng.choice(["in", "out"])
        add(
            rng.randint(0, 89),
            rng.uniform(150, 4000),
            direction,
            rng.choice(["transfer", "wire"]),
            rng.choice(COUNTERPARTIES),
        )

    if typology == "structuring":
        for _ in range(rng.randint(12, 18)):
            add(
                rng.randint(0, 89),
                rng.uniform(9000, 9950),
                "in",
                "cash_deposit",
                "Cash",
                rng.choice(BRANCHES),
            )
    elif typology == "rapid_movement":
        for _ in range(rng.randint(8, 12)):
            day, amount = rng.randint(0, 85), rng.uniform(40000, 120000)
            add(day, amount, "in", "wire", rng.choice(COUNTERPARTIES))
            add(
                day + rng.randint(0, 2),
                amount * rng.uniform(0.95, 0.99),
                "out",
                "wire",
                rng.choice(COUNTERPARTIES),
            )
    else:  # funnel
        for _ in range(rng.randint(15, 25)):
            add(
                rng.randint(0, 80),
                rng.uniform(2000, 8000),
                "in",
                "transfer",
                f"Individual {rng.randint(100, 999)}",
            )
        for day in (30, 60, 89):
            add(day, rng.uniform(50000, 90000), "out", "wire", rng.choice(COUNTERPARTIES))

    txns.sort(key=lambda t: t["date"])
    return {
        "case_id": f"CASE-{n:03d}",
        "typology": typology,
        "subjects": [
            {
                "subject_id": sid,
                "name": NAMES[n - 1],
                "occupation": rng.choice(OCCUPATIONS),
                "expected_activity": f"Monthly turnover under USD {rng.choice([10, 15, 20])},000",
                "kyc_id": f"KYC-{sid}",
            }
        ],
        "accounts": [{"account_id": acct, "subject_id": sid, "branch": home}],
        "alerts": [
            {
                "alert_id": f"ALR-{n:03d}-{i}",
                "rule": f"{typology.upper()}-{i}",
                "date": (start + timedelta(days=90 + i)).isoformat(),
            }
            for i in (1, 2)
        ],
        "transactions": txns,
    }


def make_seed(rng_seed: int = 42) -> dict:
    rng = random.Random(rng_seed)
    start = date(2026, 6, 1)
    typologies = ["structuring", "rapid_movement", "funnel"]
    cases = [_case(rng, i + 1, t, start) for i, t in enumerate(typologies)]
    # Number after sorting so ids run in date order within each case and stay unique across cases.
    n = 0
    for c in cases:
        numbered = []
        for t in c["transactions"]:
            n += 1
            numbered.append({"txn_id": f"TXN-{n:06d}", **t})
        c["transactions"] = numbered
    return {"cases": cases}


if __name__ == "__main__":
    SEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    SEED_PATH.write_text(json.dumps(make_seed(42), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {SEED_PATH}")
