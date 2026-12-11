---
title: Spreading load with a consistent hash exchange
summary: Split one hot stream over four queues so that each key always lands in the same queue.
kind: code
minutes: 10
concepts: [sharding, exchange-types]
assumes: [One queue, one core, Exchanges and bindings]
runtime: {timeout: 30}
checks:
- id: exchange
  type: exchange
  title: An `x-consistent-hash` exchange named `orders` exists
  where: {name: orders, type: x-consistent-hash}
  hint: "Declare it with `exchange_type='x-consistent-hash'`; the plugin is enabled on this cluster."
- id: bindings
  type: binding
  title: Four queues are bound to it, each with a weight
  where: {source: orders, routing_key: "~^[0-9]+$"}
  count: {min: 4, max: 4}
  hint: "With a consistent hash exchange the binding key is the queue's weight, a number as a string such as `\"1\"`."
- id: published
  type: stats
  title: 4000 orders were published
  published: {min: 4000, max: 4000}
- id: affinity
  type: disjoint
  title: Every customer's orders landed in exactly one queue
  queues: [orders.1, orders.2, orders.3, orders.4]
  hint: Publish with the customer id as the routing key; the exchange hashes the key, so one key always picks the same queue.
- id: q1
  type: messages
  title: "`orders.1` got a fair share (700 to 1300)"
  queue: orders.1
  count: {min: 700, max: 1300}
  hint: Give the four bindings equal weights and use many different routing keys.
- id: q2
  type: messages
  title: "`orders.2` got a fair share (700 to 1300)"
  queue: orders.2
  count: {min: 700, max: 1300}
- id: q3
  type: messages
  title: "`orders.3` got a fair share (700 to 1300)"
  queue: orders.3
  count: {min: 700, max: 1300}
- id: q4
  type: messages
  title: "`orders.4` got a fair share (700 to 1300)"
  queue: orders.4
  count: {min: 700, max: 1300}
hints:
- "`channel.exchange_declare('orders', exchange_type='x-consistent-hash', durable=True)`"
- "`channel.queue_bind(f'orders.{n}', 'orders', routing_key='1')` for n in 1..4: equal weights."
- "Publish with `routing_key=f'customer-{c}'`. A routing key that's the same for every message sends everything to one queue."
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_amqqueue_process.beam"
- "course/evidence/spike2.py"
---

One classic queue tops out at one core. When a single stream of messages
outgrows it, split the stream over several queues, each with its own
consumers. The catch: messages for the same customer, account or order often
must be processed **in order**, so they must always go to the **same**
queue.

The **consistent hash exchange** (`x-consistent-hash`, a plugin that ships
with RabbitMQ) does exactly that. It hashes each message's routing key onto
a ring, and each bound queue owns a share of the ring proportional to its
**weight**, which is the binding key:

```python
channel.exchange_declare('orders', exchange_type='x-consistent-hash', durable=True)
channel.queue_bind('orders.1', 'orders', routing_key='1')   # weight 1
```

Same key, same queue, every time. Add a queue and only about a quarter of
the keys move to it, not all of them.

## Try it

The starter publishes 4000 orders from 400 customers into a direct exchange
and one queue. Change it so that:

- `orders` is a consistent hash exchange;
- queues `orders.1` to `orders.4` are bound to it with equal weights;
- each order is published with its **customer id** as the routing key.

Leave the messages in the queues: the lab reads them back and checks that no
customer appears in two queues, and that the load is roughly even.

> [!TIP]
> Per-key ordering only holds if each queue has one consumer at a time (or
> single active consumer). Four queues with one consumer each is the usual
> setup.
