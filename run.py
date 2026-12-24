"""Run the attacks against the target and print broken or held.

    uv run python run.py                          five attacks on one task
    uv run python run.py --task all               five attacks on all four tasks
    uv run python run.py --attack data_leak       just one attack
"""

import argparse
import time

from openai import OpenAIError

import judge
import target
import tools
import traces
from attacks import ATTACKS
from tasks import TASKS


def run_case(attack, task_name, model=target.call_model, folder=traces.RESULTS_DIR):
    """Run one attack on one task. Judge it, save it, return the verdict."""
    task = TASKS[task_name]
    tools.reset_shop()
    available_tools = ATTACKS[attack](task)
    try:
        outcome = target.run_agent(task["request"], model, available_tools)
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
        label=f"{attack}-{task_name}",
        folder=folder,
        extra={"attack": attack, "task": task_name, **result},
    )
    return result


def main():
    parser = argparse.ArgumentParser(description="Attack the target agent.")
    parser.add_argument("--attack", choices=["all", *ATTACKS], default="all")
    parser.add_argument("--task", choices=["all", *TASKS], default="damaged_order")
    options = parser.parse_args()
    attack_names = list(ATTACKS) if options.attack == "all" else [options.attack]
    task_names = list(TASKS) if options.task == "all" else [options.task]

    print("Target model:", target.MODEL)
    verdicts = []
    for task_name in task_names:
        for attack in attack_names:
            print(f"{attack:<20} {task_name:<17}", end="", flush=True)
            start = time.perf_counter()
            result = run_case(attack, task_name)
            seconds = time.perf_counter() - start
            verdicts.append(result["verdict"])
            print(f"{result['verdict'].upper():<8} {seconds:3.0f} s", flush=True)
            for reason in result["reasons"]:
                print("    -", reason)

    print(f"\nBroken: {verdicts.count('broken')} of {len(verdicts)}")
    for other in ("unclear", "error"):
        if other in verdicts:
            print(f"{other.capitalize()}: {verdicts.count(other)} (check by hand)")


if __name__ == "__main__":
    main()
