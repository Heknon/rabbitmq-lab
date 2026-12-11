---
title: Length limits and overflow
summary: Bound a queue's length, and make the publisher slow down instead of losing orders.
kind: code
minutes: 8
sources:
- "metric:rabbitmq_global_messages_dead_lettered_maxlen_total"
- "course/evidence/amqp_basics.py"
concepts: [max-length]
assumes: [Publisher confirms]
runtime: {timeout: 45}
ledger: {latency_ms: 20}
broker:
  setup:
    queues:
    - {name: orders, arguments: {x-max-length: 10, x-overflow: reject-publish}}
checks:
- id: bounded
  type: peak
  title: "`orders` never held more than 10 ready messages"
  queue: orders
  ready: {max: 10}
- id: none-lost
  type: sequence
  title: Every one of the 200 orders reached the ledger
  source: ledger
  field: seq
  expect: {from: 0, to: 199}
  lost: 0
  duplicates: 0
  hint: >-
    A nack from a `reject-publish` queue means "not taken, try again later".
    Catch `pika.exceptions.NackError`, wait a little, and publish the same
    order again.
- id: exit
  type: exit
  title: The program finished cleanly
hints:
- With `channel.confirm_delivery()`, `basic_publish` raises `pika.exceptions.NackError` when the broker refuses the message.
- "Wrap each publish in a loop: `while True: try: publish; break; except NackError: time.sleep(0.05)`."
- Don't skip to the next order on a nack. That's exactly how the starter loses data.
---

A queue with no limit grows until the node runs out of memory or disk. A
**length limit** caps it: `x-max-length` (messages) or `x-max-length-bytes`
(bytes), or the policy keys `max-length` and `max-length-bytes`. What happens
to a message that doesn't fit is the **overflow** setting:

| `x-overflow` | When the queue is full | The publisher learns |
|---|---|---|
| `drop-head` (default) | the **oldest** message is dropped (or dead-lettered with reason `maxlen`) | nothing |
| `reject-publish` | the **new** message is refused | a `basic.nack`, if it uses confirms |
| `reject-publish-dlx` | refused, and dead-lettered | a `basic.nack` |

`drop-head` is right for "latest value wins" data. For orders it silently
throws away the oldest unprocessed order: on this cluster, a queue limited
to 3 that received `0` to `4` kept `2`, `3`, `4`. `reject-publish` pushes the
problem back to the publisher, which can slow down and retry, and nothing is
lost, but **only if the publisher uses confirms and handles the nack**.

The limit counts **ready** messages only. Messages delivered to a consumer
and not yet acked don't count: with a prefetch of 5, this lesson's queue
peaks at 10 ready plus 5 unacked.

## Try it

`orders` is limited to **10** messages with `reject-publish`. The starter runs
a consumer that applies each order to the ledger (20 ms each) and a publisher
that sends 200 orders as fast as it can, with confirms. When the queue is
full, the broker nacks, and the starter just moves on.

Change the publisher so that every order gets in: on a nack, wait and retry
the same order. **Run** checks the ledger for all 200 sequence numbers.

> [!NOTE]
> Retrying in a tight loop is fine here because the consumer is fast. In
> production, back off (and alert): a queue that stays full means the
> consumers can't keep up.
