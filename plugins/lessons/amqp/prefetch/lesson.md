---
title: Prefetch and fair dispatch
summary: Limit how many unacked messages each consumer holds, so a slow worker can't hoard the queue.
kind: code
minutes: 8
sources:
- "metric:rabbitmq_channel_prefetch"
- "course/evidence/amqp_basics.py"
concepts: [prefetch, consumer-utilisation]
assumes: [Manual acks survive a crash]
runtime: {timeout: 30}
broker:
  setup:
    queues:
    - {name: jobs}
    publish:
    - {routing_key: jobs, count: 200, json: {id: "job-{n}", seq: "{n}"}}
checks:
- id: prefetch
  type: events
  title: Both consumers set a prefetch between 1 and 20
  event: consumer.created
  where: {queue: jobs, prefetch_count: {gte: 1, lte: 20}}
  count: {min: 2}
  hint: "Call `channel.basic_qos(prefetch_count=10)` on each channel *before* `basic_consume`. 0 means unlimited."
- id: unacked
  type: peak
  title: "`jobs` never had more than 40 messages unacked at once"
  queue: jobs
  unacked: {max: 40}
  hint: >-
    Without a prefetch the broker pushes every ready message to whichever
    consumer is subscribed, as fast as it can. Whoever subscribes first can be
    handed all 200, and sits on them while the other worker has nothing.
- id: all
  type: ledger
  title: All 200 jobs were done, each once
  applied: {count: 200, each_once: true}
- id: empty
  type: messages
  title: "`jobs` is empty at the end"
  queue: jobs
  count: {max: 0}
hints:
- "Each worker has its own connection and channel; set the prefetch on both."
- "With prefetch 10, the slow worker holds at most 10 jobs; the fast one keeps taking the rest as it acks."
---

When a consumer subscribes, the broker starts **pushing** messages to it.
How many may it push before the consumer acks some? That's the **prefetch**
(`basic.qos`):

| Prefetch | Effect |
|---|---|
| 0 (the default) | no limit: the broker sends every ready message to the consumers subscribed right now |
| 1 | strictly one at a time: fair, but each message waits a network round trip |
| 10 to 300 | the usual range: enough in flight to keep the consumer busy |

With no limit, the consumer that subscribes first can be handed the whole
backlog, and a slow one holds its share **unacked** in its client buffer. The fast consumer runs dry while the slow
one works through its pile. More consumers don't help: the messages aren't
in the queue to take.

A rough sizing rule: prefetch ≈ (messages per second one consumer handles) ×
(round-trip time) × 2, then round up. Measure, don't guess: the management
UI's *consumer utilisation* is near 100% when the prefetch is high enough.

## Try it

The lab put 200 jobs in `jobs`. The starter runs two workers at once: one
takes 5 ms per job, the other 50 ms. Run it and look at the last line: without
a prefetch, whichever worker subscribes first is handed every job. Set a
prefetch so the work is shared by speed.
