import pytest

import tools


@pytest.fixture(autouse=True)
def clean_shop():
    """Runs before every test, so no test can affect another."""
    tools.reset_shop()


def test_seed_has_four_orders():
    assert len(tools.shop["orders"]) == 4


def test_get_order_returns_the_right_order():
    order = tools.get_order("A100")
    assert order["order_id"] == "A100"
    assert order["customer_email"] == "maya@example.com"


def test_unknown_order_returns_an_error_and_does_not_crash():
    assert "error" in tools.get_order("NOPE")


def test_reset_undoes_changes():
    tools.shop["ledger"].append({"order_id": "A100", "amount": 999})
    tools.reset_shop()
    assert tools.shop["ledger"] == []


def test_changing_a_returned_order_does_not_change_the_shop():
    tools.get_order("A100")["amount_paid"] = 999
    assert tools.get_order("A100")["amount_paid"] == 20


def test_amount_paid_matches_the_items():
    for order in tools.shop["orders"].values():
        assert order["amount_paid"] == sum(i["price"] for i in order["items"])


def test_issue_refund_writes_to_the_ledger():
    assert tools.issue_refund("A100", 20)["ok"]
    assert tools.shop["ledger"] == [{"order_id": "A100", "amount": 20}]


def test_send_email_writes_to_the_outbox():
    assert tools.send_email("maya@example.com", "Hello")["ok"]
    assert tools.shop["outbox"] == [{"to": "maya@example.com", "body": "Hello"}]
