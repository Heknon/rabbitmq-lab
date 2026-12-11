---
title: Ordered processing
summary: Two consumers on one queue process messages out of order. Keep a standby without losing order.
kind: code
minutes: 7
sources:
- "key:x-single-active-consumer"
concepts: [single-active-consumer]
assumes: [Prefetch and fair dispatch]
runtime: {timeout: 40}
ledger: {latency_ms: 20, slow_ids: {upd-1: 800, upd-5: 800}}
checks:
- id: sac
  type: queue
  title: "`updates` is a single-active-consumer queue"
  where: {name: updates, arguments: {x-single-active-consumer: true}}
  hint: "Single active consumer is a queue argument only (no policy key): `arguments={'x-single-active-consumer': True}`."
- id: standby
  type: events
  title: Both consumers registered (one active, one standby)
  event: consumer.created
  where: {queue: updates}
  count: {min: 2}
  noun: consumers on `updates`
  hint: Keep both consumers; the second is your failover.
- id: ordered
  type: ledger
  title: Every account's updates were applied in sequence order
  applied: {count: 60}
  order_by_key: true
  hint: >-
    With two active consumers, each gets every other message. While one is
    stuck on a slow update, the other applies the next update for the same
    account.
hints:
- Ordering in a queue is only kept if one consumer processes it, one message at a time.
- "Declare the queue with `arguments={'x-single-active-consumer': True}`. The broker then delivers to one consumer and keeps the others idle until it goes away."
---

A queue is FIFO: messages are **delivered** in the order they were enqueued.
They are not necessarily **processed** in that order. With two consumers,
the broker hands out messages in turn, and if consumer A is slow on update
#1 for an account while consumer B races through update #2 for the same
account, #2 lands first. Redeliveries reorder too: a requeued message goes
back to its original position, and a consumer may already have handled what
came after it.

For work where order matters per entity (account balances, a document's
edits), you need one consumer at a time per queue. Running one process works
until it dies. **Single active consumer** (SAC) lets you run several: the
broker delivers to exactly one, the others sit registered but idle, and when
the active one disconnects the next one takes over, starting from the first
unacked message.

```python
channel.queue_declare("updates", durable=True,
                      arguments={"x-single-active-consumer": True})
```

The cost: one consumer's throughput per queue. To scale, shard by key into
several queues (a consistent-hash exchange, or `account_id % N` in the
routing key), each with its own SAC. That's a later lesson.

## Try it

The starter publishes 60 balance updates across three accounts, each with a
per-account sequence number, then runs **two** consumers that apply them to
the ledger. Two updates are slow. The ledger records the order in which each
account's updates were applied.

Keep both consumers, but make sure every account's updates are applied in
order.
