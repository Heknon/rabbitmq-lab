---
title: Poison messages
summary: Stop one message that can never be processed from looping forever, and park it.
kind: code
minutes: 10
sources:
- "metric:rabbitmq_global_messages_redelivered_total"
- "course/evidence/amqp_basics.py"
concepts: [poison-messages, nack-requeue, dead-lettering]
assumes: [Nack, reject and requeue]
runtime: {timeout: 25}
ledger: {poison_ids: [pay-7]}
broker:
  setup:
    queues:
    - {name: payments}
    - {name: payments.parking}
  during:
  - at_s: 2
    action: publish
    routing_key: payments
    count: 20
    json: {id: "pay-{n}", amount: 25}
    properties: {content_type: application/json, message_id: "pay-{n}"}
    say: published 20 payments to `payments`
checks:
- id: bounded
  type: stats
  title: Redeliveries stayed small (at most 5)
  redelivered: {max: 5}
  hint: "`basic_nack(requeue=True)` puts a failing message straight back at the head of the queue, and it fails again at once. That's the loop."
- id: parked
  type: messages
  title: "`pay-7` is parked in `payments.parking`, once"
  queue: payments.parking
  where: {json: {id: pay-7}}
  count: {min: 1, max: 1}
  hint: After the last attempt, publish the message to `payments.parking` and ack the original.
- id: attempts
  type: ledger
  title: "`pay-7` was attempted at most 3 times, and every other payment was applied"
  applied: {count: 19, not_ids: [pay-7]}
  attempts: {max: 3}
  hint: Count attempts in a message header (say `x-attempts`) and give up after the third.
- id: empty
  type: queue
  title: "`payments` is empty at the end"
  where: {name: payments, messages: 0}
- id: exit
  type: exit
  title: The program finished on its own, before the timeout
  hint: A poison loop never goes quiet, so a consumer waiting for an idle queue never stops.
hints:
- "Classic queues don't count deliveries for you. Carry the count in the message: read `properties.headers.get('x-attempts', 0)`."
- "To retry: `basic_publish('', 'payments', body, BasicProperties(headers={'x-attempts': n + 1}, ...))`, then `basic_ack` the original."
- "After the third failure, publish to `payments.parking` instead, and ack."
---

A **poison message** is one your consumer can never process: malformed
JSON, a customer id that was deleted, an amount the downstream rejects. The
reflex handler makes it worse:

```python
except Exception:
    ch.basic_nack(method.delivery_tag, requeue=True)   # "try again later"
```

`requeue=True` doesn't mean later. The message goes back to the **head** of
the queue and is delivered again immediately, fails again, and so on: tens
of thousands of times a second, burning consumer CPU while real work waits
behind it. Every redelivery has `redelivered=True`, and the broker's
redelivery rate is how you spot it on a dashboard.

The fix is to **cap the attempts** and **park** what's left: put the message
somewhere a person can look at it (a parking or dead-letter queue), ack the
original, and carry on. Classic queues don't count deliveries (quorum queues
do, with `x-delivery-limit`), so you count them yourself:

| Option | How | Trade-off |
|---|---|---|
| Header counter | republish with `x-attempts + 1`, ack the original | simple; the retry goes to the back of the queue |
| `x-death` count | reject to a DLX that routes back (next lesson) | also gives you a delay between attempts |
| Park at once | for errors you know are permanent (a 4xx from downstream) | needs you to classify errors |

## Try it

The lab publishes 20 payments. The ledger rejects `pay-7` every time, with
HTTP 422: it will never succeed. The starter nacks failures with
`requeue=True` and loops until the run times out.

Give each payment at most **3** attempts, then park it in
`payments.parking`. Everything else must still be applied, and the program
must stop by itself once the queue is quiet.

> [!NOTE]
> Republish-then-ack isn't atomic: if the consumer dies between the two, the
> message exists twice. With publisher confirms on the retry, nothing is
> lost; the duplicate is the price of at-least-once (see *Idempotent
> consumers*).
