# Serverless Order Processing Pipeline

Event-driven order pipeline built with Python, AWS Lambda, Amazon SQS, Amazon DynamoDB and API Gateway,
run locally on LocalStack in Docker.

## Flow
- POST /orders -> API Gateway -> create-order Lambda -> SQS queue -> process-order Lambda -> DynamoDB
- After 3 failed receives, SQS moves a message to a dead-letter queue (DLQ)
- GET /orders/{id} -> API Gateway -> get-order Lambda -> DynamoDB

## Design notes
- **Async by design:** the API validates and enqueues, returning `202 Accepted`; a separate worker persists the order.
- **Idempotency:** an `Idempotency-Key` header becomes the `order_id`. The worker writes with
  `attribute_not_exists(order_id)`, so duplicate requests and SQS redeliveries never overwrite an order.
- **Failure handling:** partial batch responses (`ReportBatchItemFailures`) mean one bad message does not retry
  its whole batch. After 3 failed receives, SQS moves the message to a dead-letter queue.
- **Observability:** every handler logs structured JSON (order_id, message_id, error).
- **Testability:** handlers take their store and queue as injectable adapters, so unit tests use in-memory fakes.

## Run it
