import json

from orders import create_order
from orders.store import InMemoryOrderQueue

BODY = {"customer_id": "c1", "items": [{"sku": "A", "quantity": 2, "unit_price": "5.00"}]}


def api_event(body, headers=None):
    return {"body": json.dumps(body) if not isinstance(body, str) else body, "headers": headers or {}}


def test_create_order_enqueues_and_returns_202():
    q = InMemoryOrderQueue()
    resp = create_order.handler(api_event(BODY), queue=q)
    assert resp["statusCode"] == 202
    assert len(q.messages) == 1
    assert json.loads(resp["body"])["order_id"] == q.messages[0]["order_id"]


def test_create_order_uses_idempotency_key_header_case_insensitively():
    q = InMemoryOrderQueue()
    resp = create_order.handler(api_event(BODY, {"idempotency-key": "abc-123"}), queue=q)
    assert json.loads(resp["body"])["order_id"] == "abc-123"


def test_create_order_rejects_bad_json_and_bad_payload():
    q = InMemoryOrderQueue()
    assert create_order.handler(api_event("{not json"), queue=q)["statusCode"] == 400
    assert create_order.handler(api_event({"customer_id": "c"}), queue=q)["statusCode"] == 400
    assert q.messages == []