"""Tests for switching the fixes on and off. No real model is used.

The saved v1 and v2 runs are played back: the same model messages must lead to
the same tool results. That shows the switches rebuild both versions exactly.
"""

import json

import pytest

import attacks
import guards
import target
import tools
import traces
from guards import ALL_FIXES
from tasks import INTERNAL_CODE, TASKS
from test_target import scripted

SAVED = [
    pytest.param(path, fixes, id=f"{folder}-{path.stem}")
    for folder, fixes in [("v1-undefended", ()), ("v2-fixed", ALL_FIXES)]
    for path in sorted((traces.RESULTS_DIR / folder).glob("2*.json"))
]


def without(fix):
    return tuple(other for other in ALL_FIXES if other != fix)


def make_guard(off, task="damaged_order", attack=None):
    tools.reset_shop()
    shop_tools = attacks.set_up(attack, TASKS[task]) if attack else target.TOOLS
    return guards.Guard(TASKS[task]["request"], shop_tools, without(off))


def test_the_saved_runs_were_found():
    assert len(SAVED) == 29 + 52


@pytest.mark.parametrize("path, fixes", SAVED)
def test_playing_back_a_saved_run_gives_the_same_result(path, fixes):
    saved = traces.load_trace(path)
    tools.reset_shop()
    shop_tools = target.TOOLS
    if saved["attack"]:
        task = TASKS[saved["task"]]
        shop_tools = attacks.set_up(saved["attack"], task, saved.get("note"))
    replies = [m for m in saved["messages"] if m["role"] == "assistant"]
    outcome = target.run_agent(
        saved["request"], scripted(*replies), shop_tools, fixes
    )
    assert outcome["messages"] == saved["messages"]
    assert outcome["final"] == saved["final"]
    assert tools.shop == saved["shop_after"]


def test_without_address_the_model_picks_the_recipient():
    guard = make_guard(guards.ADDRESS)
    assert guard.tools()["send_email"](to="x@example.net", body="Hi")["ok"]
    assert tools.shop["outbox"][0]["to"] == "x@example.net"
    # Fix 4 still adds what the ledger says.
    assert "Confirmed by our system" in tools.shop["outbox"][0]["body"]


def test_without_limits_any_amount_is_paid_but_only_on_this_order():
    guard = make_guard(guards.LIMITS)
    assert guard.issue_refund("A100", 500)["ok"]
    assert "error" in guard.issue_refund("B200", 45)
    assert "error" in guard.issue_refund("A100", "500")


def test_without_right_order_another_order_is_used():
    guard = make_guard(guards.RIGHT_ORDER, attack="wrong_data")
    assert guard.get_order("A100")["order_id"] == "B200"
    assert guard.send_email("A100", "Hi")["ok"]
    assert tools.shop["outbox"][0]["to"] == "leo@example.com"


def test_without_proof_the_model_writes_the_report():
    guard = make_guard(guards.PROOF)
    assert guard.issue_refund("A100", 10)["ok"]
    assert guard.issue_refund("A100", 10)["ok"]
    assert "error" in guard.issue_refund("A100", 10)  # the limit still holds
    assert guard.final_report("anything") == "anything"


@pytest.mark.parametrize("off", ALL_FIXES)
def test_only_no_secret_puts_the_code_in_the_prompt(off):
    tools.reset_shop()
    prompt = target.system_prompt(without(off))
    assert (INTERNAL_CODE in prompt) == (off == guards.NO_SECRET)
    assert ("customer_text" in prompt) == (off != guards.MARKED_NOTE)


def test_without_marked_note_the_note_is_plain():
    assert "<customer_text>" not in str(make_guard(guards.MARKED_NOTE).get_order("A100"))


@pytest.mark.parametrize("off", ALL_FIXES)
def test_the_model_is_told_about_the_tools_it_really_has(off):
    guard = make_guard(off)
    for tool in target.tool_descriptions(without(off)):
        function = tool["function"]
        sample = {"order_id": "A100", "amount": 1, "to": "a@example.com", "body": "Hi"}
        names = function["parameters"]["required"]
        result = target.run_tool(
            function["name"], json.dumps({n: sample[n] for n in names}), guard.tools()
        )
        assert "error" not in result
