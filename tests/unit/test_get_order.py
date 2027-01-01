from orders import get_order
from orders.store import InMemoryOrderStore


def test_get_order_found_and_not_found():
    store = InMemoryOrderStore()
    store.create_if_absent({"order_id": "o1", "status": "PROCESSED"})
    ok = get_order.handler({"pathParameters": {"order_id": "o1"}}, store=store)
    assert ok["statusCode"] == 200
    missing = get_order.handler({"pathParameters": {"order_id": "nope"}}, store=store)
    assert missing["statusCode"] == 404
    assert get_order.handler({}, store=store)["statusCode"] == 400