import json
import uuid

from .logging_utils import get_logger, log
from .models import ValidationError, parse_order
from .store import default_queue

logger = get_logger("orders.create")


def _response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def _header(event, name):
    headers = event.get("headers") or {}
    for key, value in headers.items():
        if key.lower() == name.lower():
            return value
    return None


def handler(event, context=None, queue=None):
    queue = queue or default_queue()
    try:
        payload = json.loads(event.get("body") or "")
    except json.JSONDecodeError:
        log(logger, "rejected: invalid json")
        return _response(400, {"error": "body must be valid JSON"})

    idem_key = _header(event, "Idempotency-Key")
    order_id = idem_key.strip() if idem_key and idem_key.strip() else str(uuid.uuid4())

    try:
        order = parse_order(payload, order_id)
    except ValidationError as exc:
        log(logger, "rejected: validation failed", error=str(exc), order_id=order_id)
        return _response(400, {"error": str(exc)})

    message_id = queue.send(order.to_dict())
    log(logger, "order enqueued", order_id=order_id, message_id=message_id)
    return _response(202, {"order_id": order_id, "status": "ACCEPTED"})