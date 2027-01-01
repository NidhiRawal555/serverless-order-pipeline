import json
from datetime import datetime, timezone

from .logging_utils import get_logger, log
from .models import ValidationError, parse_order
from .store import default_store, to_dynamo

logger = get_logger("orders.process")


def _process_record(record, store):
    body = json.loads(record["body"])
    order = parse_order(body, body.get("order_id", ""))
    if not order.order_id:
        raise ValidationError("order_id missing")

    item = order.to_dict()
    item["status"] = "PROCESSED"
    item["processed_at"] = datetime.now(timezone.utc).isoformat()

    created = store.create_if_absent(to_dynamo(item))
    if created:
        log(logger, "order stored", order_id=order.order_id)
    else:
        log(logger, "duplicate order ignored", order_id=order.order_id)


def handler(event, context=None, store=None):
    store = store or default_store()
    failures = []
    for record in event.get("Records", []):
        message_id = record.get("messageId")
        try:
            _process_record(record, store)
        except Exception as exc:
            log(
                logger,
                "record failed",
                message_id=message_id,
                error=str(exc),
                receive_count=record.get("attributes", {}).get("ApproximateReceiveCount"),
            )
            failures.append({"itemIdentifier": message_id})
    return {"batchItemFailures": failures}