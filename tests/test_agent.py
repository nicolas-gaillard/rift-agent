from pydantic_ai.models.test import TestModel

from rift_agent.agent import build_agent, extract_trace


def test_agent_wires_all_tools(con):
    agent = build_agent(con, model=TestModel(custom_output_text="ok"))
    result = agent.run_sync("How many copies of a card can I play?")
    assert result.output == "ok"
    trace = extract_trace(result.new_messages())
    assert {call["tool"] for call in trace} == {
        "search_rules",
        "get_rule",
        "search_cards",
        "get_card",
    }
    assert all("result_preview" in call for call in trace)
