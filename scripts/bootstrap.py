import io
import json
import os
import time
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ENDPOINT = os.environ.get("LOCALSTACK_URL", "http://localhost:4566")
REGION = "us-east-1"
LAMBDA_ENDPOINT = "http://localhost.localstack.cloud:4566"
ROLE_ARN = "arn:aws:iam::000000000000:role/lambda-role"
TABLE = "orders"
QUEUE = "orders-queue"
DLQ = "orders-dlq"
SRC = Path(__file__).resolve().parents[1] / "src"

kw = dict(endpoint_url=ENDPOINT, region_name=REGION, aws_access_key_id="test", aws_secret_access_key="test")
sqs = boto3.client("sqs", **kw)
ddb = boto3.client("dynamodb", **kw)
lam = boto3.client("lambda", **kw)
apigw = boto3.client("apigateway", **kw)


def build_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in (SRC / "orders").glob("*.py"):
            zf.write(path, f"orders/{path.name}")
    return buf.getvalue()


def lambda_url(url):
    if "localhost.localstack.cloud" in url:
        return url
    return url.replace("localhost", "localhost.localstack.cloud")


def ensure_table():
    try:
        ddb.delete_table(TableName=TABLE)
        ddb.get_waiter("table_not_exists").wait(TableName=TABLE)
    except ClientError:
        pass
    ddb.create_table(
        TableName=TABLE,
        KeySchema=[{"AttributeName": "order_id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "order_id", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    ddb.get_waiter("table_exists").wait(TableName=TABLE)


def ensure_queues():
    for name in (QUEUE, DLQ):
        try:
            sqs.delete_queue(QueueUrl=sqs.get_queue_url(QueueName=name)["QueueUrl"])
            time.sleep(1)
        except ClientError:
            pass
    dlq_url = sqs.create_queue(QueueName=DLQ)["QueueUrl"]
    dlq_arn = sqs.get_queue_attributes(QueueUrl=dlq_url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    queue_url = sqs.create_queue(
        QueueName=QUEUE,
        Attributes={
            "VisibilityTimeout": "30",
            "RedrivePolicy": json.dumps({"deadLetterTargetArn": dlq_arn, "maxReceiveCount": "3"}),
        },
    )["QueueUrl"]
    queue_arn = sqs.get_queue_attributes(QueueUrl=queue_url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    return queue_url, queue_arn, dlq_url

def deploy_function(name, handler, env, code):
    try:
        lam.delete_function(FunctionName=name)
    except ClientError:
        pass
    lam.create_function(
        FunctionName=name,
        Runtime="python3.12",
        Role=ROLE_ARN,
        Handler=handler,
        Code={"ZipFile": code},
        Timeout=30,
        Environment={"Variables": {"ENDPOINT_URL": LAMBDA_ENDPOINT, **env}},
    )
    lam.get_waiter("function_active_v2").wait(FunctionName=name)
    return lam.get_function(FunctionName=name)["Configuration"]["FunctionArn"]


def add_route(api_id, parent_id, path_part, method, fn_arn):
    resource_id = parent_id
    if path_part:
        resource_id = apigw.create_resource(restApiId=api_id, parentId=parent_id, pathPart=path_part)["id"]
    apigw.put_method(restApiId=api_id, resourceId=resource_id, httpMethod=method, authorizationType="NONE")
    apigw.put_integration(
        restApiId=api_id,
        resourceId=resource_id,
        httpMethod=method,
        type="AWS_PROXY",
        integrationHttpMethod="POST",
        uri=f"arn:aws:apigateway:{REGION}:lambda:path/2015-03-31/functions/{fn_arn}/invocations",
    )
    return resource_id


def main():
    code = build_zip()
    ensure_table()
    queue_url, queue_arn, dlq_url = ensure_queues()

    create_arn = deploy_function("create-order", "orders.create_order.handler", {"ORDERS_QUEUE_URL": lambda_url(queue_url)}, code)
    deploy_function("process-order", "orders.process_order.handler", {"ORDERS_TABLE": TABLE}, code)
    get_arn = deploy_function("get-order", "orders.get_order.handler", {"ORDERS_TABLE": TABLE}, code)

    lam.create_event_source_mapping(
        EventSourceArn=queue_arn,
        FunctionName="process-order",
        BatchSize=5,
        FunctionResponseTypes=["ReportBatchItemFailures"],
    )

    for api in apigw.get_rest_apis()["items"]:
        if api["name"] == "orders-api":
            apigw.delete_rest_api(restApiId=api["id"])
    api_id = apigw.create_rest_api(name="orders-api")["id"]
    root_id = next(r["id"] for r in apigw.get_resources(restApiId=api_id)["items"] if r["path"] == "/")
    orders_id = add_route(api_id, root_id, "orders", "POST", create_arn)
    by_id = apigw.create_resource(restApiId=api_id, parentId=orders_id, pathPart="{order_id}")["id"]
    add_route(api_id, by_id, None, "GET", get_arn)
    apigw.create_deployment(restApiId=api_id, stageName="dev")

    base = f"{ENDPOINT}/restapis/{api_id}/dev/_user_request_"
    Path("build").mkdir(exist_ok=True)
    Path("build/config.json").write_text(json.dumps({"api_base": base, "queue_url": queue_url, "dlq_url": dlq_url, "table": TABLE}, indent=2))
    print("API base URL:", base)
    print("Config written to build/config.json")


if __name__ == "__main__":
    main()

    # API base URL: http://localhost:4566/restapis/p8kicm3ekv/dev/_user_request_