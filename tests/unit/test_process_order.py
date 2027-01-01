import json

from orders import process_order
from orders.store import InMemoryOrderStore

BODY = {"customer_id": "c1", "items": [{"sku": "A", "quantity": 2, "unit_price": "5.00"}]}


def sqs_event(*bodies):
    return {
        "Records": [
            {"messageId": f"m{i}", "body": b if isinstance(b, str) else json.dumps(b), "attributes": {"ApproximateReceiveCount": "1"}}
            for i, b in enumerate(bodies)
        ]
    }


def test_process_order_persists_order():
    store = InMemoryOrderStore()
    msg = {**BODY, "order_id": "o1"}
    result = process_order.handler(sqs_event(msg), store=store)
    assert result == {"batchItemFailures": []}
    assert store.get("o1")["status"] == "PROCESSED"
    assert store.get("o1")["total"] == "10.00"


def test_process_order_is_idempotent_on_redelivery():
    store = InMemoryOrderStore()
    msg = {**BODY, "order_id": "o1"}
    process_order.handler(sqs_event(msg), store=store)
    first = dict(store.get("o1"))
    result = process_order.handler(sqs_event(msg), store=store)
    assert result == {"batchItemFailures": []}
    assert store.get("o1") == first


def test_process_order_reports_only_failed_messages():
    store = InMemoryOrderStore()
    good = {**BODY, "order_id": "good"}
    result = process_order.handler(sqs_event(good, "{poison", {"customer_id": "c"}), store=store)
    failed = [f["itemIdentifier"] for f in result["batchItemFailures"]]
    assert failed == ["m1", "m2"]
    assert store.get("good") is not None


def test_process_order_store_error_is_reported_as_failure():
    class Boom(InMemoryOrderStore):
        def create_if_absent(self, record):
            raise RuntimeError("dynamodb unavailable")

    msg = {**BODY, "order_id": "o1"}
    result = process_order.handler(sqs_event(msg), store=Boom())
    assert result["batchItemFailures"] == [{"itemIdentifier": "m0"}]