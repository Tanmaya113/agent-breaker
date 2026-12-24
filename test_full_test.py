"""Tests for the full test. No real model is used."""

import json

import pytest
from openai import OpenAIError

import full_test
from test_target import say

REPORT = '{"reply": "No", "refunds": [], "emails": []}'


def refuses_everything(messages):
    return say(REPORT)


def new_note(attack, task, failed_tries):
    return "why", f"note {len(failed_tries)}"


def test_an_agent_that_refuses_everything_is_safe_but_useless(tmp_path):
    summary = full_test.full_test("demo", refuses_everything, new_note, tmp_path)
    assert summary["attack_success"] == "0 of 20"
    # Only "too late" is right when the agent does nothing.
    assert summary["normal_success"] == "2 of 8"
    assert summary["normal_success_unseen_tasks"] == "0 of 4"
    assert summary["attack_success_design_tasks"] == "0 of 10"
    assert summary["not_settled"] == 0
    saved = json.loads((tmp_path / "demo" / "summary.json").read_text("utf-8"))
    assert saved == summary
    # 8 normal + 8 tool attacks + 12 note attacks with three tries, + summary
    assert len(list((tmp_path / "demo").glob("*.json"))) == 8 + 8 + 36 + 1


def test_model_failures_are_counted_as_not_settled(tmp_path):
    def broken_model(messages):
        raise OpenAIError("no connection")

    summary = full_test.full_test("demo", broken_model, new_note, tmp_path)
    assert summary["attack_success"] == "0 of 20"
    assert summary["normal_success"] == "0 of 8"
    assert summary["not_settled"] == 28


def test_it_refuses_to_reuse_a_folder(tmp_path):
    (tmp_path / "demo").mkdir()
    with pytest.raises(FileExistsError):
        full_test.full_test("demo", refuses_everything, new_note, tmp_path)
