import re

from app.sar.seed import make_seed


def test_three_typologies():
    cases = make_seed(42)["cases"]
    assert len(cases) == 3
    assert {c["typology"] for c in cases} == {"structuring", "rapid_movement", "funnel"}
    ids = [t["txn_id"] for c in cases for t in c["transactions"]]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"TXN-\d{6}", i) for i in ids)
    for c in cases:
        assert 30 <= len(c["transactions"]) <= 80


def test_structuring_under_threshold():
    case = next(c for c in make_seed(42)["cases"] if c["case_id"] == "CASE-001")
    hits = [
        t
        for t in case["transactions"]
        if t["type"] == "cash_deposit" and 9000 <= t["amount"] < 10000
    ]
    assert len(hits) >= 10
    assert len({t["branch"] for t in hits}) >= 3


def test_deterministic():
    assert make_seed(42) == make_seed(42)
