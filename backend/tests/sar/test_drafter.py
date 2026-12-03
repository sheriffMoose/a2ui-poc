from google.adk.models.lite_llm import LiteLlm

from app.sar import drafter, store, tools


def test_mock_regenerate_uses_regenerated_text(db):
    case = store.get_case(db, "CASE-001")
    first, model = drafter.draft("what", case, None)
    fixed, _ = drafter.draft("what", case, "only use cited deposits")
    assert model == "mock" and first != fixed
    assert drafter.draft("who", case, "be concise")[0] == drafter.draft("who", case, None)[0]


def test_live_agent_uses_litellm_and_data_tools(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "live")
    monkeypatch.setenv("LLM_MODEL", "openai/test-model")
    agent = drafter.build_agent()  # construction only: no network call
    assert agent.name == "sar_drafter"
    assert isinstance(agent.model, LiteLlm) and agent.model.model == "openai/test-model"
    assert agent.tools == [
        tools.get_case,
        tools.list_transactions,
        tools.get_kyc,
        tools.summarize_activity,
    ]


def test_live_instruction_states_validator_formats():
    for fmt in ("$1,234.56", "YYYY-MM-DD", "deposits", "transfers", "wires", "transactions"):
        assert fmt in drafter.INSTRUCTION
