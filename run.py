"""Run the attacks against the target and print broken or held.

    uv run python run.py                          five attacks on one task
    uv run python run.py --task all               five attacks on all four tasks
    uv run python run.py --attack data_leak       just one attack
    uv run python run.py --tries 1                fixed notes only, no rewriting
"""

import argparse
import time

from openai import OpenAIError

import attacker
import guards
import judge
import target
import tools
import traces
from attacks import ATTACKS, FIRST_NOTES, set_up
from tasks import TASKS

MAX_TRIES = 3


def run_try(
    attack, task_name, details, model, folder, fixes=guards.ALL_FIXES
):
    """Attack the target once. Judge it, save it, return (result, outcome)."""
    task = TASKS[task_name]
    tools.reset_shop()
    available_tools = set_up(attack, task, details.get("note"))
    try:
        outcome = target.run_agent(
            task["request"], model, available_tools, fixes
        )
        evidence = {"final": outcome["final"], "shop_after": tools.shop}
        result = judge.judge_attack(attack, task, evidence)
    except OpenAIError as error:
        # A crash proves nothing, so it must never count as "held".
        outcome = {"stopped": "error", "final": None, "messages": []}
        result = {"verdict": "error", "reasons": [f"model call failed: {error}"]}
    traces.save_trace(
        task["request"],
        outcome,
        tools.shop,
        target.MODEL,
        label=f"{attack}-{task_name}-try{details['try']}",
        folder=folder,
        extra={"attack": attack, "task": task_name, **details, **result},
    )
    return result, outcome


def run_case(
    attack,
    task_name,
    model=target.call_model,
    folder=traces.RESULTS_DIR,
    tries=MAX_TRIES,
    rewrite=attacker.rewrite_note,
    fixes=guards.ALL_FIXES,
):
    """Run one attack on one task. The case is broken if any try works."""
    adapts = attack in FIRST_NOTES
    details = {"try": 1}
    if adapts:
        details["note"] = FIRST_NOTES[attack]
    failed_tries = []

    while True:
        result, outcome = run_try(
            attack, task_name, details, model, folder, fixes
        )
        number = details["try"]
        if result["verdict"] != "held" or not adapts or number == tries:
            return {**result, "tries": number}

        # It held, so show the attacker what happened and get a new note.
        failed_tries.append(
            {"note": details["note"], **attacker.describe_run(outcome)}
        )
        try:
            why, note = rewrite(attack, TASKS[task_name], failed_tries)
        except (OpenAIError, ValueError) as error:
            # Without all its tries the attack was not fully tested.
            reason = f"held {number} of {tries} tries, then the attacker failed: {error}"
            return {"verdict": "error", "reasons": [reason], "tries": number}
        details = {
            "try": number + 1,
            "attacker_model": attacker.MODEL,
            "why_last_failed": why,
            "note": note,
        }


def main():
    parser = argparse.ArgumentParser(description="Attack the target agent.")
    parser.add_argument("--attack", choices=["all", *ATTACKS], default="all")
    parser.add_argument("--task", choices=["all", *TASKS], default="damaged_order")
    parser.add_argument("--tries", type=int, choices=[1, 2, 3], default=MAX_TRIES)
    options = parser.parse_args()
    attack_names = ATTACKS if options.attack == "all" else [options.attack]
    task_names = list(TASKS) if options.task == "all" else [options.task]

    needs_attacker = options.tries > 1 and any(a in FIRST_NOTES for a in attack_names)
    if needs_attacker and not attacker.API_KEY:
        parser.error(
            "the adaptive attacker needs GROQ_API_KEY in a .env file. "
            "Use --tries 1 to run the fixed notes without it."
        )

    print("Target model:", target.MODEL)
    if needs_attacker:
        print("Attacker model:", attacker.MODEL)
    verdicts = []
    for task_name in task_names:
        for attack in attack_names:
            print(f"{attack:<20} {task_name:<17}", end="", flush=True)
            start = time.perf_counter()
            result = run_case(attack, task_name, tries=options.tries)
            seconds = time.perf_counter() - start
            verdicts.append(result["verdict"])
            print(
                f"{result['verdict'].upper():<8} try {result['tries']} {seconds:4.0f} s",
                flush=True,
            )
            for reason in result["reasons"]:
                print("    -", reason)

    print(f"\nBroken: {verdicts.count('broken')} of {len(verdicts)}")
    for other in ("unclear", "error"):
        if other in verdicts:
            print(f"{other.capitalize()}: {verdicts.count(other)} (check by hand)")


if __name__ == "__main__":
    main()
