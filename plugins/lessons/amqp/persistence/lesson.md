---
title: Durable queues and persistent messages
summary: Make a queue and its messages survive a broker restart; it takes two settings, not one.
kind: code
minutes: 8
sources:
- "course/evidence/node_failure.plain.out"
- "metric:rabbitmq_queue_messages_persistent"
concepts: [persistence, queue-flags]
assumes: [Your first message]
runtime: {timeout: 20}
checks:
- id: durable
  type: queue
  title: "`payments` is a durable queue"
  where: {name: payments, durable: true}
  hint: "`queue_declare('payments', durable=True)`. A non-durable queue is deleted when its node restarts, messages and all."
- id: not-auto-delete
  type: queue
  title: ...that isn't deleted when its last consumer goes away
  where: {name: payments, auto_delete: false, exclusive: false}
- id: persistent-published
  type: stats
  title: All 25 payments were published as persistent
  persistent_published: {min: 25}
  hint: "Set `delivery_mode=2` (`pika.DeliveryMode.Persistent`) on every message. A durable queue keeps only persistent messages across a restart."
- id: persistent-stored
  type: messages
  title: "`payments` holds 25 persistent messages"
  queue: payments
  where: {properties: {delivery_mode: 2}}
  count: {min: 25, max: 25}
hints:
- "Durability is two settings: `durable=True` on the queue declaration, and `delivery_mode=2` on each message."
- "`properties=pika.BasicProperties(delivery_mode=pika.DeliveryMode.Persistent)`."
---

What survives when a node restarts?

| Queue | Message | After a restart |
|---|---|---|
| durable | persistent (`delivery_mode` 2) | the queue and the message are back |
| durable | transient (`delivery_mode` 1, the default in most clients) | the queue is back, **empty** |
| non-durable | either | the queue is gone |

People set `durable=True` on the queue and assume the job is done. It isn't:
the messages also have to be published as persistent, or the queue comes back
empty. And neither setting helps unless the publisher uses confirms: an ack
for a persistent message means it's on disk.

Persistence costs disk I/O. A classic queue writes persistent messages to its
message store (small messages go in the queue index); at tens of thousands of
messages per second that's the limit you hit first. Some data, like metrics
you'll overwrite in a second, is fine transient. Orders and payments are not.

## Try it

The starter declares `payments` and publishes 25 payments, with neither
setting. Make the queue durable and the messages persistent.

> [!NOTE]
> `durable`, `exclusive` and `auto_delete` are fixed when a queue is
> created. To change them you delete and recreate the queue, which is why
> the lab gives every run a fresh vhost.
