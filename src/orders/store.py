import json
import os
from typing import Optional
from decimal import Decimal


class InMemoryOrderStore:
    def __init__(self):
        self.items = {}

    def create_if_absent(self, record: dict) -> bool:
        if record["order_id"] in self.items:
            return False
        self.items[record["order_id"]] = record
        return True

    def get(self, order_id: str) -> Optional[dict]:
        return self.items.get(order_id)


class InMemoryOrderQueue:
    def __init__(self):
        self.messages = []

    def send(self, body: dict) -> str:
        self.messages.append(body)
        return f"msg-{len(self.messages)}"

def _boto3_kwargs() -> dict:
    kwargs = {"region_name": os.environ.get("AWS_REGION", "us-east-1")}
    endpoint = os.environ.get("ENDPOINT_URL")
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return kwargs


class DynamoOrderStore:
    def __init__(self, table_name: str, resource=None):
        if resource is None:
            import boto3  # imported here so unit tests don't need boto3

            resource = boto3.resource("dynamodb", **_boto3_kwargs())
        self._table = resource.Table(table_name)

    def create_if_absent(self, record: dict) -> bool:
        try:
            self._table.put_item(
                Item=record,
                ConditionExpression="attribute_not_exists(order_id)",
            )
            return True
        except Exception as exc:
            code = getattr(exc, "response", {}).get("Error", {}).get("Code")
            if code == "ConditionalCheckFailedException":
                return False
            raise

    def get(self, order_id: str) -> Optional[dict]:
        return self._table.get_item(Key={"order_id": order_id}).get("Item")


class SqsOrderQueue:
    def __init__(self, queue_url: str, client=None):
        if client is None:
            import boto3

            client = boto3.client("sqs", **_boto3_kwargs())
        self._client = client
        self._url = queue_url

    def send(self, body: dict) -> str:
        resp = self._client.send_message(QueueUrl=self._url, MessageBody=json.dumps(body, default=str))
        return resp["MessageId"]       

def default_store():
    return DynamoOrderStore(os.environ["ORDERS_TABLE"])


def default_queue():
    return SqsOrderQueue(os.environ["ORDERS_QUEUE_URL"])


def to_dynamo(value):
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: to_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_dynamo(v) for v in value]
    return value 