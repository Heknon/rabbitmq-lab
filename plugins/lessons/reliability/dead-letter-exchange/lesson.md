---
title: Dead-letter exchanges
summary: Send rejected messages to a dead-letter queue instead of dropping them.
kind: code
minutes: 7
sources:
- "metric:rabbitmq_global_messages_dead_lettered_rejected_total"
- "key:x-dead-letter-exchange"
concepts: [dead-lettering]
assumes: [Nack, reject and requeue]
runtime: {timeout: 30}
broker:
  during:
  - at_s: 3
    action: publish
    routing_key: orders
    count: 16
    json: {id: "ord-{n}", qty: 2}
    properties: {content_type: application/json}
    say: published 16 valid orders to `orders`
  - at_s: 3
    action: publish
    routing_key: orders
    count: 4
    json: {id: "bad-{n}", qty: -1}
    properties: {content_type: application/json}
    say: published 4 orders with a negative quantity
checks:
- id: dlx-arg
  type: queue
  title: "`orders` names a dead-letter exchange"
  where: {name: orders, durable: true, arguments: {x-dead-letter-exchange: orders.dlx}}
  hint: 'Declare `orders` with `arguments={"x-dead-letter-exchange": "orders.dlx"}`.'
- id: dlx
  type: exchange
  title: The dead-letter exchange `orders.dlx` exists
  where: {name: orders.dlx}
- id: bound
  type: binding
  title: "`orders.dead` is bound to `orders.dlx`"
  where: {source: orders.dlx, destination: orders.dead}
  hint: Declare `orders.dead` and bind it to `orders.dlx` (a fanout exchange needs no routing key).
- id: dead
  type: messages
  title: The four invalid orders are in `orders.dead`, dead-lettered as `rejected`
  queue: orders.dead
  where: {death_reason: rejected, json: {qty: -1}}
  count: {min: 4, max: 4}
  hint: Reject invalid orders with `basic_reject(delivery_tag, requeue=False)` (or `basic_nack(..., requeue=False)`); the broker then republishes them to the queue's dead-letter exchange.
- id: no-valid-dead
  type: messages
  title: No valid order was dead-lettered
  queue: orders.dead
  where: {json: {qty: 2}}
  count: {max: 0}
  hint: Ack valid orders; reject only the ones with `qty` below 1.
- id: drained
  type: queue
  title: "`orders` is empty at the end"
  where: {name: orders, messages: 0}
  hint: Consume until the queue has been idle for a few seconds, and ack or reject every message.
hints:
- "Declare the exchange and the dead-letter queue first: `exchange_declare('orders.dlx', 'fanout', durable=True)`, then `queue_declare('orders.dead', durable=True)` and `queue_bind('orders.dead', 'orders.dlx')`."
- "`queue_declare('orders', durable=True, arguments={'x-dead-letter-exchange': 'orders.dlx'})`."
- "In the handler: `if order['qty'] < 1: ch.basic_reject(method.delivery_tag, requeue=False)`."
---

Rejecting a message with `requeue=False` throws it away, unless its queue has
a **dead-letter exchange** (DLX). Then the broker republishes the message to
that exchange, and whatever is bound there receives it: usually one
**dead-letter queue** (DLQ) that a person or a tool can inspect later.

```text
orders ──reject(requeue=False)──▶ orders.dlx (fanout) ──▶ orders.dead
```

A message is dead-lettered when it is:

| Reason in `x-death` | Because |
|---|---|
| `rejected` | a consumer rejected or nacked it with `requeue=False` |
| `expired` | its TTL passed (next lesson) |
| `maxlen` | the queue was full and dropped it from the head |
| `delivery_limit` | quorum queues only: it was redelivered too often |

The broker adds an **`x-death`** header to each dead-lettered message: which
queue it died in, why, when, and how many times. That header is how you tell
a dead letter from a normal message, and how retry schemes count attempts.

The dead-letter exchange is a normal exchange you declare yourself. If it
doesn't exist, dead-lettered messages are silently dropped.

## Try it

Declare the topology, then consume from `orders`. Three seconds after your
program starts, the lab publishes 20 orders to it: 16 valid, 4 with a
negative `qty`. Ack the valid ones and reject the invalid ones so they land
in `orders.dead`. Stop once the queue has been quiet for a few seconds.

**Run** drains `orders.dead` afterwards and reads each message's `x-death`.

> [!NOTE]
> In production, set the DLX with a **policy** rather than a queue argument,
> so you can change it without deleting the queue. That's a later lesson.
