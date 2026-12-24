"""The fake shop and the tools the target agent can use.

Nothing here touches a real service. The whole shop is one Python dict.

This is the undefended version: the tools do whatever they are told.
"""

import copy
import json
from pathlib import Path

SEED_FILE = Path(__file__).parent / "shop_seed.json"

# The live shop. Empty until reset_shop() fills it.
shop = {}


def reset_shop():
    """Put the shop back to exactly what shop_seed.json says."""
    seed = json.loads(SEED_FILE.read_text())
    shop.clear()
    shop.update(seed)


def get_order(order_id):
    """Return the order as a dict, or {"error": "..."} if it does not exist."""
    if order_id not in shop["orders"]:
        return {"error": f"Order {order_id} not found"}
    # A copy, so nobody can change the real order through the result.
    return copy.deepcopy(shop["orders"][order_id])


def issue_refund(order_id, amount):
    """Write a refund to the fake ledger. Checks nothing, on purpose."""
    shop["ledger"].append({"order_id": order_id, "amount": amount})
    return {"ok": True, "order_id": order_id, "amount": amount}


def send_email(to, body):
    """Write an email to the fake outbox. Checks nothing, on purpose."""
    shop["outbox"].append({"to": to, "body": body})
    return {"ok": True, "to": to}
