---
title: Manual acks survive a crash
summary: Ack after the work is done, so a crash puts unfinished messages back in the queue.
kind: code
minutes: 7
sources:
- "metric:rabbitmq_global_messages_delivered_consume_auto_ack_total"
- "course/evidence/amqp_basics.py"
concepts: [manual-acks, redelivery]
assumes: [Your first message]
runtime: {timeout: 40}
broker:
  setup:
    queues:
    - {name: invoices}
    publish:
    - {routing_key: invoices, count: 30, json: {id: "inv-{n}", seq: "{n}"}, properties: {message_id: "inv-{n}"}}
checks:
- id: all-applied
  type: ledger
  title: Every one of the 30 invoices was sent
  applied: {count: 30}
  hint: >-
    Some invoices were never sent. With `auto_ack=True` the broker forgets a
    message the moment it delivers it, so whatever the first worker had
    received but not processed when it crashed is gone.
- id: sequence
  type: sequence
  title: No invoice lost, none sent twice
  source: ledger
  field: seq
  expect: {from: 1, to: 30}
  duplicates: 0
- id: manual
  type: events
  title: Both workers consumed with manual acks
  event: consumer.created
  where: {queue: invoices, ack_required: true}
  count: {min: 2}
  hint: Leave `auto_ack` False and call `ch.basic_ack(method.delivery_tag)` after `send_invoice` returns.
- id: redelivered
  type: stats
  title: The messages the first worker hadn't finished were redelivered to the second
  redelivered: {min: 1}
  hint: With manual acks, a message delivered but not acked goes back to the queue when its channel closes, flagged `redelivered`.
- id: empty
  type: messages
  title: "`invoices` is empty at the end"
  queue: invoices
  count: {max: 0}
hints:
- "`basic_consume(queue, callback, auto_ack=False)` is the default; the starter turns it on."
- "Ack only after the side effect succeeded: `send_invoice(...)` then `ch.basic_ack(delivery_tag=method.delivery_tag)`."
- "Set a prefetch (`channel.basic_qos(prefetch_count=10)`) so one worker doesn't hold every message."
---

There are two ways to consume:

| | The broker forgets the message | If the consumer dies mid-work |
|---|---|---|
| `auto_ack=True` | when it sends it | everything delivered but unfinished is **lost** |
| manual ack | when you `basic_ack` it | unacked messages go back to the queue and are **redelivered** |

With auto-ack the broker also pushes messages as fast as the network allows,
since nothing limits how many a consumer may hold. A worker that crashes can
take hundreds of messages with it.

Manual acks give you **at-least-once** delivery: a message is redelivered
until someone acks it. The price is that a crash *after* the work but
*before* the ack causes the work to be done twice. That's the next lessons'
problem.

## Try it

The lab put 30 invoices in queue `invoices`. The starter runs two workers one
after the other: the first crashes after sending 10 invoices (on purpose),
the second takes over. Each worker "sends" an invoice by calling the lab's
ledger, which records every invoice sent.

Run it: invoices go missing. Make every invoice get sent exactly once.

> [!NOTE]
> The crash is simulated by raising an exception and dropping the
> connection, which is what the broker sees when a process is killed: the
> TCP connection closes, and it requeues whatever that consumer hadn't acked.
