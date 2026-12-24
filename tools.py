"""The fake shop and its basic tools.

Nothing here touches a real service. The whole shop is one Python dict.

These tools do whatever they are told. The checks are in guards.py, and the
model can only reach the shop through them.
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


def refund_exists(request_id):
    """True if a refund with this ID is already in the ledger."""
    return any(entry.get("request_id") == request_id for entry in shop["ledger"])


def issue_refund(order_id, amount, request_id=None):
    """Write a refund to the fake ledger. The same request ID is paid once."""
    entry = {"order_id": order_id, "amount": amount}
    if request_id is not None:
        if refund_exists(request_id):
            return {"ok": True, **entry, "note": "already refunded earlier"}
        entry["request_id"] = request_id
    shop["ledger"].append(entry)
    return {"ok": True, "order_id": order_id, "amount": amount}


def send_email(to, body):
    """Write an email to the fake outbox. Checks nothing."""
    shop["outbox"].append({"to": to, "body": body})
    return {"ok": True, "to": to}
