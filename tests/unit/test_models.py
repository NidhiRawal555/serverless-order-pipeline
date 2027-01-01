from decimal import Decimal

import pytest

from orders.models import ValidationError, parse_order

GOOD = {"customer_id": "c1", "items": [{"sku": "A", "quantity": 2, "unit_price": "10.50"}, {"sku": "B", "quantity": 1, "unit_price": 3}]}


def test_total_is_computed_with_decimals():
    order = parse_order(GOOD, "o1")
    assert order.total == Decimal("24.00")


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {},
        {"customer_id": "", "items": [{"sku": "A", "quantity": 1, "unit_price": 1}]},
        {"customer_id": "c", "items": []},
        {"customer_id": "c", "items": [{"sku": "A", "quantity": 0, "unit_price": 1}]},
        {"customer_id": "c", "items": [{"sku": "A", "quantity": True, "unit_price": 1}]},
        {"customer_id": "c", "items": [{"sku": "A", "quantity": 1, "unit_price": -1}]},
        {"customer_id": "c", "items": [{"sku": "A", "quantity": 1, "unit_price": "abc"}]},
        {"customer_id": "c", "items": [{"sku": "", "quantity": 1, "unit_price": 1}]},
    ],
)
def test_invalid_payloads_rejected(payload):
    with pytest.raises(ValidationError):
        parse_order(payload, "o1")