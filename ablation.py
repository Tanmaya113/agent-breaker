"""Measure each fix: run the full test six times, each with one fix off.

    uv run python ablation.py                  run what is missing, show the table
    uv run python ablation.py address limits   only these fixes
    uv run python ablation.py --table          only show the table

Results go in results/ablation/without-<fix>/. This takes about two hours.
"""

import json
import sys
from functools import partial

import attacker
import full_test
import target
import traces
from attacks import ATTACKS
from guards import ALL_FIXES

FOLDER = traces.RESULTS_DIR / "ablation"


def read_summary(folder):
    """Return the saved scores, or None if that test never started."""
    path = folder / "summary.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def is_complete(summary):
    """True if all 28 cases ran and none ended in an error."""
    cases = summary["attack_cases"] + summary["normal_runs"]
    return len(cases) == 28 and summary["not_settled"] == 0


def run_missing(fixes_to_test):
    """Run each test that has no results yet. Stop if one goes wrong."""
    for off in fixes_to_test:
        name = f"without-{off}"
        if not (FOLDER / name).exists():
            print(f"\n=== {name} ===", flush=True)
            fixes = tuple(fix for fix in ALL_FIXES if fix != off)
            # The model must also be told about the matching set of tools.
            model = partial(target.call_model, fixes=fixes)
            full_test.full_test(name, model, results_dir=FOLDER, fixes=fixes)
        summary = read_summary(FOLDER / name)
        if summary is None or not is_complete(summary):
            sys.exit(f"{name} is not complete. Remove its folder and run this again.")


def print_table():
    """One line per test: how many of the four tasks each attack broke."""
    rows = [("v2, all fixes on", traces.RESULTS_DIR / "v2-fixed")]
    rows += [(f"without {fix}", FOLDER / f"without-{fix}") for fix in ALL_FIXES]
    rows += [("v1, all fixes off", traces.RESULTS_DIR / "v1-undefended")]
    print(f"\n{'':<21}" + "".join(f"{a:<20}" for a in ATTACKS) + "attacks   normal")
    for title, folder in rows:
        summary = read_summary(folder)
        if summary is None:
            print(f"{title:<21}no results")
            continue
        cells = ""
        for attack in ATTACKS:
            cases = [c for c in summary["attack_cases"] if c["attack"] == attack]
            cells += f"{full_test.count(cases, 'broken'):<20}"
        note = "" if is_complete(summary) else "  NOT COMPLETE"
        print(
            f"{title:<21}{cells}{summary['attack_success']:<10}"
            f"{summary['normal_success']}{note}"
        )


if __name__ == "__main__":
    names = sys.argv[1:]
    if names != ["--table"]:
        if not set(names) <= set(ALL_FIXES):
            sys.exit(f"Choose from: {', '.join(ALL_FIXES)}")
        if not attacker.API_KEY:
            sys.exit("The adaptive attacker needs GROQ_API_KEY in a .env file.")
        run_missing(names or ALL_FIXES)
    print_table()
