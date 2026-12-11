---
title: Message properties and headers
summary: Give every message an id, a content type, a timestamp and the headers consumers need.
kind: code
minutes: 5
sources:
- "target/plugins/rabbit-3.13.7/ebin/mc_amqpl.beam"
concepts: [message-properties]
assumes: [Your first message]
runtime: {timeout: 20}
broker:
  setup:
    queues:
    - {name: orders}
checks:
- id: count
  type: messages
  title: "`orders` holds the 5 orders"
  queue: orders
  count: {min: 5, max: 5}
- id: message-id
  type: messages
  title: Each has a `message_id` like `ord-1` ... `ord-5`
  queue: orders
  where: {properties: {message_id: "~^ord-[1-5]$"}}
  count: {min: 5}
  hint: "Set `message_id=f\"ord-{n}\"` in `pika.BasicProperties`. Consumers use it to spot duplicates."
- id: content-type
  type: messages
  title: Each says its body is JSON
  queue: orders
  where: {properties: {content_type: application/json}}
  count: {min: 5}
  hint: "`content_type='application/json'`."
- id: timestamp
  type: messages
  title: Each carries the time it was published
  queue: orders
  where: {properties: {timestamp: {gt: 1700000000}}}
  count: {min: 5}
  hint: "`timestamp=int(time.time())`: AMQP timestamps are whole seconds since the epoch."
- id: tenant
  type: messages
  title: "Each has a `tenant` header with the order's tenant"
  queue: orders
  where: {headers: {tenant: "~^(shop-eu|shop-us)$"}}
  count: {min: 5}
  hint: "`headers={'tenant': order['tenant']}`."
- id: persistent
  type: messages
  title: Each is persistent (`delivery_mode` 2)
  queue: orders
  where: {properties: {delivery_mode: 2}}
  count: {min: 5}
  hint: "`delivery_mode=pika.DeliveryMode.Persistent` (or 2)."
hints:
- "Build one `pika.BasicProperties(...)` per message and pass it as `properties=` to `basic_publish`."
- "`message_id`, `content_type`, `timestamp` and `delivery_mode` are fields of `BasicProperties`; anything else goes in `headers`."
---

The body is opaque bytes to RabbitMQ. Everything the broker, and your
consumers, know about a message is in its **properties**:

| Property | What for |
|---|---|
| `message_id` | a unique id. Consumers use it to detect duplicates, which *will* happen |
| `content_type` | how to decode the body: `application/json`, `application/protobuf` |
| `timestamp` | when it was published (seconds). Lets a consumer measure lag |
| `delivery_mode` | 2 = persistent: written to disk in a durable queue |
| `correlation_id`, `reply_to` | request/reply |
| `expiration` | a per-message TTL in milliseconds, as a string |
| `headers` | a table of your own keys: tenant, schema version, trace context |

Properties cost a few bytes and save hours in an incident. "Which order is
this, when was it sent, and is it the same one we saw before?" is
unanswerable without them.

## Try it

The starter publishes five orders to queue `orders` with bare bodies. Give
each one a `message_id` of `ord-<n>`, a JSON content type, a timestamp, a
`tenant` header copied from the order, and make it persistent.

When the run ends the lab reads every message back and checks its properties.
