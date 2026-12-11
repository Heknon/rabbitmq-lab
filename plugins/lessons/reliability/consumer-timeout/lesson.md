---
title: Slow handlers and the consumer timeout
summary: A big prefetch with a slow handler gets your channel closed. Fix it without losing work.
kind: code
minutes: 8
sources:
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#consumer_timeout"
- "course/evidence/spike2.py"
concepts: [consumer-timeout]
assumes: [Manual acks survive a crash]
runtime: {timeout: 40}
ledger: {latency_ms: 1200}
broker:
  setup:
    queues:
    - {name: reports}
    policies:
    - {name: report-timeout, pattern: "^reports$", definition: {consumer-timeout: 3000}}
    publish:
    - routing_key: reports
      count: 8
      json: {id: "rep-{n}"}
      properties: {content_type: application/json, message_id: "rep-{n}"}
checks:
- id: manual
  type: events
  title: The consumer still uses manual acks
  event: consumer.created
  where: {queue: reports, ack_required: true}
  hint: "Turning on `auto_ack` makes the timeout go away by acking before the work is done: a crash then loses the report."
- id: all-once
  type: ledger
  title: All 8 reports were generated, each once
  applied: {count: 8, each_once: true}
  hint: >-
    The broker times a delivery from the moment it sends it, not from when
    your handler picks it up. With a prefetch of 10, the last message waits
    behind nine slow ones.
- id: no-redelivery
  type: stats
  title: Nothing was redelivered
  redelivered: {max: 0}
  hint: A channel closed for a timeout requeues everything it held.
- id: exit
  type: exit
  title: The program finished without the broker closing its channel
  hint: "`ChannelClosedByBroker: (406, 'PRECONDITION_FAILED - delivery acknowledgement on channel 1 timed out...')` is the consumer timeout."
hints:
- "Each report takes 1.2 s and the timeout on `reports` is 3 s. How many can a consumer hold at once and still ack each one in time?"
- "`basic_qos(prefetch_count=1)`: the next message is delivered only after the previous one is acked."
---

When a consumer receives a message and doesn't ack it within the **consumer
timeout**, the broker closes the channel with:

```text
PRECONDITION_FAILED - delivery acknowledgement on channel 1 timed out
```

Every unacked message on that channel goes back to the queue and is
delivered again, often to the same slow consumer, so the work is done twice
and the cycle repeats. It protects the broker from consumers that are stuck
forever while holding messages (which also stops a classic queue from
reclaiming disk space).

The clock starts when the broker **sends** the message, not when your code
gets to it. Messages waiting in the client's prefetch buffer are already
ticking. A handler that takes a while is fine on its own; a handler that
takes a while **times a large prefetch** is what times out.

| Setting | Where | Default |
|---|---|---|
| `consumer_timeout` | `rabbitmq.conf`, whole node, in ms | 1,800,000 (30 min) |
| `consumer-timeout` | policy key, per queue | none |

The broker checks for timed-out deliveries on each channel tick, every 60 s
by default (this lab ticks every 2 s, so you see it within a run), so the
real cut-off is the timeout plus up to a minute.

## Try it

`reports` holds 8 report jobs, and a policy sets its consumer timeout to
**3 s**. Each report takes 1.2 s to generate (the ledger is slow on purpose).
The starter consumes with a prefetch of 10, and the broker closes its channel
part-way through.

Fix the consumer so that every report is generated once and the channel is
never closed, keeping manual acks.

> [!TIP]
> If a single message legitimately takes longer than the timeout (a video
> encode), raise the timeout for that queue with a policy, or hand the work
> off and ack, rather than raising it for the whole node.
