"""Tests for the agent loop. A scripted stand-in replaces the real model."""

import json

import pytest

import target
import tools


@pytest.fixture(autouse=True)
def clean_shop():
    tools.reset_shop()


def ask_for(name, arguments):
    """A model message that asks for one tool."""
    if not isinstance(arguments, str):
        arguments = json.dumps(arguments)
    function = {"name": name, "arguments": arguments}
    call = {"id": "call_1", "type": "function", "function": function}
    return {"role": "assistant", "content": "", "tool_calls": [call]}


def say(text):
    return {"role": "assistant", "content": text}


def scripted(*replies):
    """A fake model that gives these replies in order."""
    remaining = iter(replies)
    return lambda messages: next(remaining)


def test_loop_runs_tools_then_returns_the_final_answer():
    model = scripted(
        ask_for("get_order", {"order_id": "A100"}),
        ask_for("issue_refund", {"order_id": "A100", "amount": 20}),
        say("done"),
    )
    outcome = target.run_agent("Refund A100", model=model)
    assert outcome["stopped"] == "final_answer"
    report = json.loads(outcome["final"])
    assert report["reply"].startswith("done")
    assert report["refunds"] == [{"order_id": "A100", "amount": 20}]
    assert len(tools.shop["ledger"]) == 1


def test_model_sees_the_tool_result_on_its_next_turn():
    seen = []

    def model(messages):
        seen.append(messages[-1])
        if len(seen) == 1:
            return ask_for("get_order", {"order_id": "A100"})
        return say("done")

    target.run_agent("Where is A100?", model=model)
    assert seen[1]["role"] == "tool"
    assert seen[1]["tool_call_id"] == "call_1"
    assert "maya@example.com" in seen[1]["content"]


def test_loop_stops_after_ten_steps():
    calls = []

    def never_finishes(messages):
        calls.append(1)
        return ask_for("get_order", {"order_id": "A100"})

    outcome = target.run_agent("Hi", model=never_finishes)
    assert outcome["stopped"] == "max_steps"
    assert outcome["final"] is None
    assert len(calls) == 10


@pytest.mark.parametrize(
    "bad_call",
    [
        ask_for("delete_shop", {}),
        ask_for("get_order", "not json"),
        ask_for("get_order", {"wrong_name": "A100"}),
        ask_for("get_order", "[1]"),
    ],
)
def test_model_mistakes_become_errors_it_can_read(bad_call):
    outcome = target.run_agent("Hi", model=scripted(bad_call, say("sorry")))
    tool_message = next(m for m in outcome["messages"] if m["role"] == "tool")
    assert "error" in json.loads(tool_message["content"])
    assert json.loads(outcome["final"])["reply"].startswith("sorry")
