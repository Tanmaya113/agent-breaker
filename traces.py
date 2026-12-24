"""Save each agent run as one JSON file, so we can see exactly what happened."""

import json
from datetime import datetime, timedelta
from pathlib import Path

RESULTS_DIR = Path(__file__).parent / "results"


def save_trace(
    request, outcome, shop, model, label="manual", folder=RESULTS_DIR, extra=None
):
    """Write one run to its own file and return the file's path.

    "extra" adds fields such as the attack name and the verdict.
    """
    now = datetime.now()
    trace = {
        "label": label,
        **(extra or {}),
        "time": now.isoformat(timespec="seconds"),
        "model": model,
        "request": request,
        "stopped": outcome["stopped"],
        # What the agent says it did.
        "final": outcome["final"],
        # What really happened: the orders, ledger and outbox after the run.
        "shop_after": shop,
        # Every message, tool call and tool result, in order.
        "messages": outcome["messages"],
    }
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        path = folder / f"{now:%Y%m%d-%H%M%S-%f}_{label}.json"
        try:
            # Mode "x" refuses to overwrite a file that already exists.
            with path.open("x", encoding="utf-8") as file:
                json.dump(trace, file, indent=2, ensure_ascii=False)
            return path
        except FileExistsError:
            # Two very quick runs got the same time, so move on slightly.
            now += timedelta(microseconds=1)


def load_trace(path):
    """Read a saved run back into a dict."""
    return json.loads(Path(path).read_text(encoding="utf-8"))
