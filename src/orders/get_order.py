import json
from decimal import Decimal

from .logging_utils import get_logger, log
from .store import default_store

logger = get_logger("orders.get")


def _json_default(value):
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"not serializable: {type(value)}")


def handler(event, context=None, store=None):
    store = store or default_store()
    order_id = (event.get("pathParameters") or {}).get("order_id")
    if not order_id:
        return {"statusCode": 400, "body": json.dumps({"error": "order_id required"})}
    item = store.get(order_id)
    if item is None:
        log(logger, "order not found", order_id=order_id)
        return {"statusCode": 404, "body": json.dumps({"error": "order not found"})}
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(item, default=_json_default),
    }