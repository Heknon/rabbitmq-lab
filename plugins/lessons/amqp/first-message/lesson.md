---
title: Your first message
summary: Declare a queue, publish ten messages to it, and consume them back.
kind: code
minutes: 6
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_exchange_type_direct.beam"
- "api:/api/queues/{vhost}"
concepts: [amqp-model, default-exchange, connections-channels]
assumes: [Python basics]
runtime: {timeout: 20}
checks:
- id: queue
  type: queue
  title: A durable queue named `hello` exists
  where: {name: hello, durable: true}
- id: published
  type: stats
  title: Ten messages were published
  published: {min: 10, max: 10}
  hint: Publish exactly ten, one per `basic_publish` call.
- id: consumed
  type: stats
  title: All ten were delivered back to your consumer
  delivered: {min: 10}
  hint: Consume from `hello` with `basic_consume` and `start_consuming()`.
- id: acked
  type: events
  title: Your consumer used manual acks
  event: consumer.created
  where: {queue: hello, ack_required: true}
  hint: Leave `auto_ack` at its default (False) and call `basic_ack` yourself.
- id: empty
  type: messages
  title: Every message was acked, so the queue is empty when your program ends
  queue: hello
  count: {max: 0}
  hint: A message you received but never acked goes back to the queue when your connection closes.
- id: one-connection
  type: events
  title: Your program opened one connection
  event: connection.created
  count: {max: 1}
  noun: connections
  hint: Open one connection and reuse it for publishing and consuming.
hints:
- "`channel.queue_declare(queue='hello', durable=True)` creates the queue if it isn't there."
- "Publish with `channel.basic_publish(exchange='', routing_key='hello', body=...)`: the default exchange routes by queue name."
- "Consume with `channel.basic_consume('hello', on_message)` and `channel.start_consuming()`; stop after ten with `channel.stop_consuming()`."
---

A RabbitMQ client opens one **connection** (a TCP socket) and, inside it,
one or more **channels**. Everything happens on a channel: declaring queues,
publishing, consuming.

A publisher never puts a message *into a queue*. It publishes to an
**exchange** with a **routing key**, and the exchange decides which queues get
a copy. Every vhost has a nameless **default exchange** (`""`) that routes a
message to the queue whose name equals the routing key. That's why the
"hello world" of RabbitMQ looks like it publishes straight to a queue.

```python
import os, pika

conn = pika.BlockingConnection(pika.URLParameters(os.environ["AMQP_URL"]))
ch = conn.channel()
ch.queue_declare(queue="hello", durable=True)
ch.basic_publish(exchange="", routing_key="hello", body=b"hi")
```

A consumer asks the broker to **push** messages to a callback, and
**acknowledges** each one when it's done with it. Until then the message is
*unacked*: still owned by the broker, so it isn't lost if the consumer dies.

## Try it

The starter connects and declares nothing. Declare `hello`, publish ten
messages, then consume all ten, ack each one, and exit.

Your program gets its own vhost on the lab's cluster for every run: `AMQP_URL`
in the Environment tab points at it. After the run, the Broker tab shows the
queues your code left behind and every message that went through.

> [!NOTE]
> `durable=True` means the queue *definition* survives a broker restart. It
> says nothing about the messages in it: that comes later, in
> *Durable queues and persistent messages*.
