---
title: Nack, reject and requeue
summary: Drop messages that can never succeed, and retry the ones that failed for a passing reason.
kind: code
minutes: 7
sources:
- "metric:rabbitmq_global_messages_dead_lettered_rejected_total"
concepts: [nack-requeue]
assumes: [Manual acks survive a crash]
runtime: {timeout: 30}
broker:
  setup:
    queues:
    - {name: payments}
    publish:
    - {routing_key: payments, count: 20, json: {id: "pay-{n}", seq: "{n}", amount: "{n}0"}}
    - {routing_key: payments, count: 3, json: {id: "bad-{n}", seq: "10{n}", amount: "oops"}}
ledger:
  fail_ids: [pay-4, pay-11, pay-17]
  fail_until_s: 3
checks:
- id: valid-once
  type: ledger
  title: All 20 valid payments were charged, each exactly once
  applied: {count: 20, each_once: true, ids: [pay-4, pay-11, pay-17]}
  hint: "`pay-4`, `pay-11` and `pay-17` fail with 503 for the first few seconds. That's temporary: requeue them and they'll succeed later."
- id: invalid-never
  type: ledger
  title: The 3 malformed payments never reached the payment provider
  applied: {not_ids: [bad-1, bad-2, bad-3]}
- id: redeliveries
  type: stats
  title: "Few redeliveries: malformed messages weren't requeued, transient failures were retried with a pause"
  redelivered: {max: 25}
  hint: >-
    A message nacked with `requeue=True` goes straight back to the head of
    the queue and is redelivered at once. Do that with a message that can
    never succeed and it loops forever, thousands of times a second. Reject
    malformed messages with `requeue=False`, and pause briefly before
    requeueing a transient failure.
- id: empty
  type: messages
  title: "`payments` is empty at the end"
  queue: payments
  count: {max: 0}
  hint: Every message needs an answer, ack or reject. A message left unacked when the program exits goes back to the queue.
hints:
- "Malformed (the amount isn't a number): `ch.basic_reject(method.delivery_tag, requeue=False)`. The broker drops it, or dead-letters it if the queue has a DLX."
- "Transient (the provider answered 503): `time.sleep(0.5)` then `ch.basic_nack(method.delivery_tag, requeue=True)`."
---

Not every message can be processed. When the consumer can't, it has three
answers besides `basic_ack`:

| Call | Effect |
|---|---|
| `basic_reject(tag, requeue=False)` | drop the message (or dead-letter it, if the queue has a DLX) |
| `basic_nack(tag, requeue=True)` | put it back in the queue, near the head; it will be redelivered, usually at once |
| `basic_nack(tag, multiple=True, ...)` | the same for every unacked message up to `tag` |

`basic_reject` and `basic_nack` differ only in that `nack` can cover several
messages. The important choice is **requeue**, and it depends on *why* the
processing failed:

- **Permanent**: the message is malformed, or refers to something that
  doesn't exist. Retrying will fail the same way forever. Don't requeue.
- **Transient**: the database timed out, the provider returned 503. Retrying
  later may well work. Requeue, but not in a tight loop.

A requeued message comes back immediately, so a consumer that requeues every
failure turns one bad message into a loop that burns CPU on the consumer
and the broker. This is the most common cause of a "redelivery storm".

## Try it

The lab put 23 payments in `payments`: 20 valid and 3 malformed (the amount
isn't a number). The payment provider (the ledger) also fails three of the
valid ones with 503 for the first 3 seconds of the run.

The starter requeues every failure. Make it reject the malformed payments
and retry the transient failures until they succeed.

> [!NOTE]
> Rejecting without a dead-letter exchange throws the message away. That's
> rarely what you want in production: the *Dead letters* module shows how to
> keep them.
