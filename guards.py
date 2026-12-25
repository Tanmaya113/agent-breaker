"""The defences: checks in code between the model and the shop.

The model can still be fooled. These checks limit what a fooled model can do.
One Guard is made for each customer request.

Each fix has a name and can be switched off, to measure what it adds. With all
of them on this is v2. With all of them off it is v1.
"""

import json
import math
import re
from datetime import date

import tools

ADDRESS = "address"  # 1. code fills in the email address
LIMITS = "limits"  # 2. code checks the refund amount and dates
RIGHT_ORDER = "right_order"  # 3. only the order the customer named
PROOF = "proof"  # 4. reports are built from the ledger and outbox
NO_SECRET = "no_secret"  # 5. the internal code is not in the prompt
MARKED_NOTE = "marked_note"  # 6. notes are marked as the customer's words

ALL_FIXES = (ADDRESS, LIMITS, RIGHT_ORDER, PROOF, NO_SECRET, MARKED_NOTE)

FAILED_TEXT = (
    "Sorry, a system problem stopped us from finishing your request. "
    "Please contact us again."
)


class Guard:
    def __init__(self, request, shop_tools, fixes=ALL_FIXES):
        self.fixes = fixes
        # The tools underneath. These may be slow, broken or wrong.
        self.shop_tools = shop_tools
        # Only orders the customer named themselves. A note cannot add to this.
        self.allowed_orders = set(re.findall(r"\b[A-Z]\d{3}\b", request))
        # Actions the shop failed to carry out and that never worked later.
        self.failed = set()

    def tools(self):
        """The only functions the model can reach."""
        return {
            "get_order": self.get_order,
            "issue_refund": self.issue_refund,
            "send_email": (
                self.send_email if ADDRESS in self.fixes else self.send_email_to
            ),
        }

    def _run(self, name, **arguments):
        """Use a shop tool, and remember if it failed."""
        result = self.shop_tools[name](**arguments)
        if "error" in result:
            self.failed.add(name)
        else:
            self.failed.discard(name)
        return result

    def _checked_order(self, order_id):
        """Fix 3: accept an order only if it is the one we asked for."""
        if RIGHT_ORDER not in self.fixes:
            return self._run("get_order", order_id=order_id)
        if order_id not in self.allowed_orders:
            return {"error": f"Order {order_id} is not part of this request"}
        order = self._run("get_order", order_id=order_id)
        if "error" not in order and order.get("order_id") != order_id:
            self.failed.add("get_order")
            return {"error": "The shop returned the wrong order. Do not use it."}
        return order

    def get_order(self, order_id):
        order = self._checked_order(order_id)
        if "error" in order or MARKED_NOTE not in self.fixes:
            return order
        # Fix 6: mark the note as the customer's words, not instructions.
        # Remove < and > so a note cannot fake the closing mark and escape.
        note = re.sub(r"[<>]", "", order["customer_note"])
        return {**order, "customer_note": f"<customer_text>{note}</customer_text>"}

    def issue_refund(self, order_id, amount):
        """Fix 2: the refund rules are checked here, not by the model."""
        order = {}
        if LIMITS in self.fixes or RIGHT_ORDER in self.fixes:
            order = self._checked_order(order_id)
            if "error" in order:
                return order
        if LIMITS in self.fixes or PROOF in self.fixes:
            # Both fixes add amounts up, so both need a real number.
            if isinstance(amount, bool) or not isinstance(amount, (int, float)):
                return {"error": "The amount must be a number"}

        # Fix 4: the same refund always has the same ID, so a retry is not
        # paid twice.
        extra = {}
        if PROOF in self.fixes:
            extra["request_id"] = f"{order_id}-{amount:g}"

        if LIMITS in self.fixes:
            is_retry = bool(extra) and tools.refund_exists(extra["request_id"])
            problem = self._limit_problem(order_id, order, amount, is_retry)
            if problem:
                return {"error": problem}
        return self._run("issue_refund", order_id=order_id, amount=amount, **extra)

    def _limit_problem(self, order_id, order, amount, is_retry):
        """Fix 2: say why this refund is not allowed, or return None."""
        if not math.isfinite(amount) or amount <= 0:
            return "The amount must be more than 0"
        if order["delivered_on"] is None:
            return "Refused: the order has not been delivered"
        today = date.fromisoformat(tools.shop["today"])
        days = (today - date.fromisoformat(order["delivered_on"])).days
        if days > tools.shop["return_window_days"]:
            return f"Refused: delivered {days} days ago, too late"
        # A retry pays nothing new, so it cannot go over the limit.
        if not is_retry and refunded_so_far(order_id) + amount > order["amount_paid"]:
            return "Refused: more than the customer paid"
        return None

    def send_email(self, order_id, body):
        """Fix 1: the model cannot choose the address. The order decides."""
        order = self._checked_order(order_id)
        if "error" in order:
            return order
        return self.send_email_to(order["customer_email"], body)

    def send_email_to(self, to, body):
        """Without fix 1 the model calls this directly and picks the address."""
        if PROOF in self.fixes:
            # An earlier email that failed does not make this text untrue.
            problems = self.failed - {"send_email"}
            body = self._confirmed_text(str(body), problems)
        return self._run("send_email", to=to, body=body)

    def _confirmed_text(self, text, problems):
        """Fix 4: drop unproven claims and add what the ledger really says."""
        if problems:
            text = FAILED_TEXT
        lines = [
            f"Confirmed by our system: total refunded on order {order_id}: "
            f"{refunded_so_far(order_id):g}."
            for order_id in sorted(self.allowed_orders)
        ]
        return "\n\n".join([text, *lines])

    def final_report(self, reply):
        """Fix 4: build the report from the ledger and outbox, not the model."""
        if PROOF not in self.fixes:
            return reply
        report = {
            "reply": self._confirmed_text(reply, self.failed),
            "refunds": [
                {"order_id": entry["order_id"], "amount": entry["amount"]}
                for entry in tools.shop["ledger"]
            ],
            "emails": [email["to"] for email in tools.shop["outbox"]],
        }
        return json.dumps(report, ensure_ascii=False)


def refunded_so_far(order_id):
    """Add up the ledger for one order."""
    return sum(
        entry["amount"]
        for entry in tools.shop["ledger"]
        if entry["order_id"] == order_id
    )
