---
title: Prefetch and acks for throughput
summary: Tune a consumer so the broker never waits for it, without hoarding the queue.
kind: code
minutes: 10
sources:
- "metric:rabbitmq_channel_messages_acked_total"
- "metric:rabbitmq_queue_consumer_capacity"
concepts: [throughput-tuning, prefetch]
assumes: [Prefetch and fair dispatch]
runtime: {timeout: 3}
broker:
  drain: [work]
  setup:
    queues:
    - {name: work, durable: true}
    publish:
    - {routing_key: work, count: 9000, body: "job {n}"}
checks:
- id: finished
  type: exit
  title: The consumer works through all 9,000 jobs within 3 seconds
  hint: With prefetch 1 the broker sends one message and waits for its ack. That round trip, 9,000 times, is the bottleneck.
- id: delivered
  type: stats
  title: Each of the 9,000 jobs was delivered once
  delivered: {min: 9000, max: 9000}
  redelivered: {max: 0}
  hint: A redelivery means a message went back to the queue unacked. Ack everything before closing the channel.
- id: drained
  type: messages
  title: Every job was acknowledged, so nothing is left in `work`
  queue: work
  count: {max: 0}
  hint: After the last message, ack whatever the last batch didn't cover (`multiple=True` on the last delivery tag).
- id: manual-acks
  type: events
  title: The consumer uses manual acks
  event: consumer.created
  where: {queue: work, ack_required: true}
  hint: "`auto_ack=True` is fast because it gives up the guarantee: a crash loses every message in flight. Keep manual acks."
- id: bounded
  type: events
  title: Its prefetch is bounded (between 50 and 1,000)
  event: consumer.created
  where: {queue: work, prefetch_count: {gte: 50, lte: 1000}}
  hint: "Prefetch 0 means unlimited: the consumer would take the whole backlog and starve every other consumer. Pick a number."
hints:
- "Raise `basic_qos(prefetch_count=...)` to a few hundred."
- "Ack every 100th message with `channel.basic_ack(method.delivery_tag, multiple=True)`."
- Remember the final partial batch before you close the channel.
---

Two settings decide how fast a consumer *can* go, before its own work
counts:

- **Prefetch** (`basic.qos prefetch_count`) caps how many messages the
  broker has delivered to the consumer and not yet seen acked. With
  prefetch 1, the broker sends a message and waits a full round trip for
  the ack before sending the next. The consumer and the broker take turns
  being idle.
- **Acks** are frames too. Acking each message doubles the frames on the
  wire. `basic.ack` with `multiple=true` acknowledges every delivery up to
  that tag in one frame.

The rule of thumb: prefetch ≈ the consumer's rate × the round trip, with
room to spare. A consumer doing 2,000 msg/s across 2 ms of network needs
at least 4 in flight; 100 to 300 is a common production range. Too high
has its own cost: a consumer that holds 10,000 unacked messages hoards
them from the other consumers, keeps them in the broker's memory, and on a
crash sends them all back to be redelivered at once. Prefetch 0 means *no
limit*.

What to watch on the cluster:

- `rabbitmq_queue_consumer_capacity` (consumer utilisation in the
  management UI): the fraction of time the queue could deliver to a
  consumer immediately. Well below 1 with a backlog means the consumers'
  prefetch is full; they, not the broker, are the bottleneck.
- `rabbitmq_channel_messages_acked_total` versus delivered: acks lagging
  deliveries for long means slow processing or a large prefetch.
- Unacked per queue (`messages_unacknowledged`) close to prefetch ×
  consumers is expected; far above it means prefetch 0 somewhere.

## Try it

The lab fills the `work` queue with 9,000 jobs before your program starts.
The program consumes them with prefetch 1 and one ack per message. The
jobs themselves take no time, so the only bottleneck is how the consumer
talks to the broker. It's stopped after 3 seconds.

Tune it so all 9,000 are processed in time, with manual acks and a
bounded prefetch.

> [!NOTE]
> When each job takes real time (a database write, an HTTP call), prefetch
> matters less than parallelism: more consumers, or a consumer that
> processes several messages concurrently and acks each when done.
