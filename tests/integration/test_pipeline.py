import json
import time
import uuid
from pathlib import Path

import pytest

CONFIG = Path(__file__).resolve().parents[2] / "build" / "config.json"
pytestmark = pytest.mark.skipif(not CONFIG.exists(), reason="run scripts/bootstrap.py first")

BODY = {"customer_id": "c1", "items": [{"sku": "A", "quantity": 2, "unit_price": "5.00"}]}


@pytest.fixture(scope="module")
def cfg():
    return json.loads(CONFIG.read_text())


def _wait_for(fn, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        result = fn()
        if result:
            return result
        time.sleep(1)
    return None


def test_order_flows_from_api_to_dynamodb(cfg):
    import requests

    r = requests.post(f"{cfg['api_base']}/orders", json=BODY)
    assert r.status_code == 202
    order_id = r.json()["order_id"]

    def fetch():
        got = requests.get(f"{cfg['api_base']}/orders/{order_id}")
        return got.json() if got.status_code == 200 else None

    order = _wait_for(fetch)
    assert order and order["status"] == "PROCESSED" and order["total"] == "10.00"


def test_duplicate_idempotency_key_creates_one_order(cfg):
    import requests

    key = str(uuid.uuid4())
    for _ in range(2):
        r = requests.post(f"{cfg['api_base']}/orders", json=BODY, headers={"Idempotency-Key": key})
        assert r.status_code == 202
    got = _wait_for(lambda: (g := requests.get(f"{cfg['api_base']}/orders/{key}")).status_code == 200 and g.json())
    assert got["order_id"] == key


def test_poison_message_lands_in_dead_letter_queue(cfg):
    import boto3

    kw = dict(endpoint_url="http://localhost:4566", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test")
    sqs = boto3.client("sqs", **kw)
    sqs.send_message(QueueUrl=cfg["queue_url"], MessageBody="{not valid json")

    def in_dlq():
        return sqs.receive_message(QueueUrl=cfg["dlq_url"], MaxNumberOfMessages=1, WaitTimeSeconds=2).get("Messages")

    assert _wait_for(in_dlq, timeout=150)