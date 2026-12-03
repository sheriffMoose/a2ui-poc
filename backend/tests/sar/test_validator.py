from app.sar import mock_drafts, validator

CASE = {
    "subjects": [{"kyc_id": "KYC-S001"}],
    "transactions": [
        {"txn_id": "TXN-000001", "date": "2026-06-01", "amount": 9569.0},
        {"txn_id": "TXN-000002", "date": "2026-06-03", "amount": 9106.27},
    ],
}


def claim(sentence):
    [c] = validator.validate(sentence, CASE)
    return c


def test_supported_claim():
    c = claim("The subject deposited $9,569.00 in cash on 2026-06-01 [TXN-000001].")
    assert c == {
        "sentence": "The subject deposited $9,569.00 in cash on 2026-06-01 [TXN-000001].",
        "supported": True,
        "reason": "",
    }


def test_narrative_glue_supported():
    assert claim("This pattern is consistent with structuring.")["supported"]


def test_unsupported_no_citation():
    c = claim("The subject deposited $9,569.00 in cash.")
    assert (c["supported"], c["reason"]) == (False, "no citation")


def test_wrong_amount():
    c = claim("The subject deposited $9,999.00 [TXN-000001].")
    assert (c["supported"], c["reason"]) == (False, "amount mismatch")


def test_missing_id():
    c = claim("The subject deposited cash [TXN-999999].")
    assert (c["supported"], c["reason"]) == (False, "unknown id TXN-999999")


def test_wrong_count():
    c = claim("The subject made 3 deposits [TXN-000001] [TXN-000002].")
    assert (c["supported"], c["reason"]) == (False, "count mismatch")


def test_wrong_date():
    c = claim("The first deposit was on 2026-06-02 [TXN-000001].")
    assert (c["supported"], c["reason"]) == (False, "date mismatch")


def test_sum_of_cited_amounts_ok():
    c = claim(
        "Between 2026-06-01 and 2026-06-03 the subject made 2 deposits totalling $18,675.27 "
        "[TXN-000001] [TXN-000002]."
    )
    assert c["supported"], c


def test_splits_sentences():
    claims = validator.validate("Glue text. It cost $1.00 [TXN-000001].", CASE)
    assert [c["supported"] for c in claims] == [True, False]


def test_all_mock_drafts_supported_except_case1_what():
    from app.sar import store, tools

    for case_id, sections in mock_drafts.MOCK.items():
        case = store.get_case(tools.db(), case_id)
        assert list(sections) == store.SECTION_KEYS
        for key, text in sections.items():
            claims = validator.validate(text, case)
            bad = [c for c in claims if not c["supported"]]
            assert validator.ID.search(text), (case_id, key)
            if (case_id, key) == ("CASE-001", "what"):
                assert [c["reason"] for c in bad] == ["amount mismatch"]
            else:
                assert bad == [], (case_id, key, bad)
    fixed = mock_drafts.REGENERATED["CASE-001"]["what"]
    case = store.get_case(tools.db(), "CASE-001")
    assert all(c["supported"] for c in validator.validate(fixed, case))


def test_empty_draft_is_unsupported():
    for text in ("", "   "):
        assert validator.validate(text, CASE) == [
            {"sentence": "", "supported": False, "reason": "empty draft"}
        ]
