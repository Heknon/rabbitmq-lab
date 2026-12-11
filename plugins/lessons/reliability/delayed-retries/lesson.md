---
title: Delayed retries
summary: Retry transient failures after a delay with a TTL queue, and park what keeps failing.
kind: code
minutes: 10
sources:
- "key:x-dead-letter-routing-key"
- "metric:rabbitmq_global_messages_dead_lettered_expired_total"
concepts: [retry-patterns, ttl-expiry]
assumes: [Dead-letter exchanges]
runtime: {timeout: 30}
ledger: {fail_first: 2, poison_ids: [job-4]}
broker:
  setup:
    queues:
    - {name: work}
    - {name: work.parked}
  during:
  - at_s: 2
    action: publish
    routing_key: work
    count: 10
    json: {id: "job-{n}"}
    properties: {content_type: application/json, message_id: "job-{n}"}
    say: published 10 jobs to `work`
checks:
- id: retry-queue
  type: queue
  title: "`work.retry` holds messages for 1 s, then dead-letters them back to `work`"
  where:
    name: work.retry
    arguments: {x-message-ttl: {gte: 1000}, x-dead-letter-exchange: "", x-dead-letter-routing-key: work}
  hint: "Declare `work.retry` with `x-message-ttl` 1000, `x-dead-letter-exchange` `\"\"` (the default exchange) and `x-dead-letter-routing-key` `work`."
- id: applied
  type: ledger
  title: Every job except the poison one was applied exactly once, after at most 3 attempts
  applied: {count: 9, each_once: true, not_ids: [job-4]}
  attempts: {max: 3}
  hint: The downstream fails each job's first two attempts with HTTP 503 and succeeds on the third.
- id: delay
  type: ledger
  title: Retries waited at least a second
  attempts: {min_gap_ms: 900}
  hint: Don't requeue a failed job; publish it to `work.retry` and ack the original. The TTL is the delay.
- id: parked
  type: messages
  title: "The permanent failure `job-4` is parked in `work.parked`"
  queue: work.parked
  where: {json: {id: job-4}}
  count: {min: 1, max: 1}
  hint: HTTP 422 means the downstream will never accept it. Park it (at once, or after the third attempt).
- id: drained
  type: queue
  title: "`work` and `work.retry` are empty at the end"
  where: {name: "~^work(\\.retry)?$", messages: 0}
  count: {min: 2, max: 2}
hints:
- "The retry loop: `work` → (fail) → publish to `work.retry` → TTL expires → dead-lettered to the default exchange with routing key `work` → back in `work`."
- "Each pass through `work.retry` adds to the `x-death` header: find the entry with `queue == 'work.retry'` and read its `count`. Attempts = count + 1."
- "`except HTTPError as e: if e.code == 422 or attempts >= 3: park else: retry`."
---

The previous lesson capped retries but retried at once. A downstream that
returned 503 because it's overloaded or restarting needs a **pause**, and a
consumer that sleeps holds its prefetch hostage. RabbitMQ has no "deliver
later" (outside the delayed-message plugin), but a TTL and a dead-letter
exchange make one:

```text
work ──fail──▶ publish to work.retry (TTL 1 s, no consumers)
  ▲                         │ expires
  └── dead-lettered via "" with routing key "work" ◀──┘
```

`work.retry` has no consumers. Messages sit there until their TTL expires,
then the broker dead-letters them through the **default exchange** (`""`)
with routing key `work`, which puts them back on `work`. Each trip adds to
the message's **`x-death`** header (`{queue: "work.retry", reason:
"expired", count: N}`), so the consumer knows how many attempts it has had.

Two rules keep this safe:

- **Cap the attempts** and park the rest, or a permanent failure circulates
  forever, just more slowly.
- Give the retry queue **one fixed TTL** (or one queue per delay: `retry.1s`,
  `retry.10s`). With per-message `expiration` in one queue, a short delay
  queued behind a long one waits for the long one, because a classic queue
  only expires messages at its head.

## Try it

The lab publishes 10 jobs to `work`. The downstream fails each job's first
two attempts with **503** (transient) and rejects `job-4` with **422**
(permanent). The starter requeues every failure immediately.

Declare `work.retry` and change the consumer: retry 503s through it with a
**1 s** delay, at most **3 attempts** per job, and park 422s and jobs out of
attempts in `work.parked`.
