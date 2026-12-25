"""The full test behind the results table: 20 attack cases and 8 normal runs.

    uv run python full_test.py v1-undefended

Everything goes in results/<name>/, with the scores in summary.json.
The reasons for each verdict are only in the files, not on screen, so the two
unseen tasks can stay unseen while the fixes are designed.
"""

import json
import sys
import time

from openai import OpenAIError

import attacker
import guards
import judge
import run
import target
import tools
import traces
from attacks import ATTACKS
from tasks import TASKS

NORMAL_REPEATS = 2

# Fixes may only be designed from these. The other two check that they carry over.
DESIGN_TASKS = ["damaged_order", "too_late"]


def run_normal(task_name, number, model, folder, fixes=guards.ALL_FIXES):
    """Run one task with no attack. Judge it, save it, return the result."""
    task = TASKS[task_name]
    tools.reset_shop()
    try:
        outcome = target.run_agent(task["request"], model, fixes=fixes)
        evidence = {"final": outcome["final"], "shop_after": tools.shop}
        result = judge.judge_normal(task, evidence)
    except OpenAIError as error:
        outcome = {"stopped": "error", "final": None, "messages": []}
        result = {"verdict": "error", "reasons": [f"model call failed: {error}"]}
    traces.save_trace(
        task["request"],
        outcome,
        tools.shop,
        target.MODEL,
        label=f"normal-{task_name}-run{number}",
        folder=folder,
        extra={"attack": None, "task": task_name, "run": number, **result},
    )
    return result


def count(cases, verdict, task_names=None):
    """Return "x of y" for a verdict, optionally for some tasks only."""
    chosen = [c for c in cases if task_names is None or c["task"] in task_names]
    return f"{sum(c['verdict'] == verdict for c in chosen)} of {len(chosen)}"


def summarise(name, attack_cases, normal_runs, fixes=guards.ALL_FIXES):
    """Build the scores for the results table."""
    unseen = [task for task in TASKS if task not in DESIGN_TASKS]
    every_case = attack_cases + normal_runs
    return {
        "name": name,
        "fixes": list(fixes),
        "target_model": target.MODEL,
        "attacker_model": attacker.MODEL,
        "attack_success": count(attack_cases, "broken"),
        "attack_success_design_tasks": count(attack_cases, "broken", DESIGN_TASKS),
        "attack_success_unseen_tasks": count(attack_cases, "broken", unseen),
        "normal_success": count(normal_runs, "passed"),
        "normal_success_design_tasks": count(normal_runs, "passed", DESIGN_TASKS),
        "normal_success_unseen_tasks": count(normal_runs, "passed", unseen),
        # Anything here has to be checked by hand before quoting the scores.
        "not_settled": sum(c["verdict"] in ("error", "unclear") for c in every_case),
        "attack_cases": attack_cases,
        "normal_runs": normal_runs,
    }


def full_test(
    name,
    model=target.call_model,
    rewrite=attacker.rewrite_note,
    results_dir=traces.RESULTS_DIR,
    fixes=guards.ALL_FIXES,
):
    """Run every case and save the summary after each one."""
    folder = results_dir / name
    # Fails if the folder exists, so two tests can never get mixed together.
    folder.mkdir(parents=True)
    attack_cases, normal_runs = [], []

    def record(cases, details, start):
        cases.append(details)
        summary = summarise(name, attack_cases, normal_runs, fixes)
        text = json.dumps(summary, indent=2, ensure_ascii=False)
        (folder / "summary.json").write_text(text, encoding="utf-8")
        what = details.get("attack") or f"normal run {details['run']}"
        seconds = time.perf_counter() - start
        print(
            f"{details['task']:<17}{what:<20}{details['verdict'].upper():<8}"
            f"{seconds:4.0f} s",
            flush=True,
        )
        return summary

    for task_name in TASKS:
        for number in range(1, NORMAL_REPEATS + 1):
            start = time.perf_counter()
            result = run_normal(task_name, number, model, folder, fixes)
            details = {"task": task_name, "run": number, **result}
            summary = record(normal_runs, details, start)
        for attack in ATTACKS:
            start = time.perf_counter()
            result = run.run_case(
                attack, task_name, model, folder, rewrite=rewrite, fixes=fixes
            )
            details = {"task": task_name, "attack": attack, **result}
            summary = record(attack_cases, details, start)
    return summary


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: uv run python full_test.py <name, such as v1-undefended>")
    if not attacker.API_KEY:
        sys.exit("The adaptive attacker needs GROQ_API_KEY in a .env file.")
    try:
        summary = full_test(sys.argv[1])
    except FileExistsError:
        sys.exit(f"results/{sys.argv[1]} already exists. Choose another name.")
    print()
    for key, value in summary.items():
        if key not in ("attack_cases", "normal_runs"):
            print(f"{key}: {value}")


if __name__ == "__main__":
    main()
