import pytest

from sar import store, tools


@pytest.fixture(autouse=True)
def db():
    tools.conn = store.init_db(":memory:")
    yield
    tools.conn = None


def test_summarize_activity_totals():
    txns = tools.list_transactions("CASE-001")
    s = tools.summarize_activity("CASE-001")
    assert s["total_in"] == pytest.approx(sum(t["amount"] for t in txns if t["direction"] == "in"))
    assert s["total_out"] == pytest.approx(
        sum(t["amount"] for t in txns if t["direction"] == "out")
    )
    assert s["date_from"] == min(t["date"] for t in txns)
    assert s["date_to"] == max(t["date"] for t in txns)
    assert s["txn_count"] == len(txns)


def test_list_transactions_filters():
    rows = tools.list_transactions("CASE-001", {"type": "cash_deposit", "max_amount": 9999.99})
    assert rows
    assert all(r["type"] == "cash_deposit" and r["amount"] <= 9999.99 for r in rows)


def test_get_case_unknown_raises():
    with pytest.raises(KeyError):
        tools.get_case("CASE-999")
