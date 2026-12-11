---
title: Queues that are falling behind
summary: Find queues that hold messages but have no consumers, and meet the queue that fools that alert.
kind: query
minutes: 8
concepts: [consumer-utilisation, long-queues]
assumes: [Why queues should be short]
sources:
- "metric:rabbitmq_detailed_queue_consumers"
- "metric:rabbitmq_detailed_queue_messages_ready"
query:
  backend: victoriametrics
  language: metricsql
  range_s: 900
  examples:
  - {label: Consumers per queue, query: 'sum by (queue) (rabbitmq_detailed_queue_consumers{vhost="pipeline"})'}
  - {label: Consumer utilisation, query: 'avg by (queue) (rabbitmq_detailed_queue_consumer_utilisation{vhost="pipeline"})'}
checks:
- id: shape
  type: query
  title: Combine depth and consumers per queue
  must_include: [rabbitmq_detailed_queue_messages_ready, rabbitmq_detailed_queue_consumers, queue]
  expect:
    columns: [queue]
- id: answer
  type: query
  title: Queues in `pipeline` that had ready messages in the last 2 minutes and have no consumers
  reference: 'sum by (queue) (max_over_time(rabbitmq_detailed_queue_messages_ready{vhost="pipeline"}[2m])) > 0 unless sum by (queue) (rabbitmq_detailed_queue_consumers{vhost="pipeline"}) > 0'
  tolerance: 0.3
  hint: "Take the max over 2 minutes so a queue that was just drained still counts, then drop queues that have consumers with `unless`."
  success: "`reporting` shows up, but nothing is wrong with it: it's a batch job that drains with `basic.get` every 30 s, and polling doesn't count as a consumer. Any queue that's fed but never consumed (here maybe `orders.dead`) shows up too, and that one deserves a look."
hints:
- "`a unless b` keeps series of `a` that have no matching series in `b` (matching on the labels they share, here `queue`)."
- "Depth: `sum by (queue) (max_over_time(rabbitmq_detailed_queue_messages_ready{vhost=\"pipeline\"}[2m])) > 0`."
- "Answer: `sum by (queue) (max_over_time(rabbitmq_detailed_queue_messages_ready{vhost=\"pipeline\"}[2m])) > 0 unless sum by (queue) (rabbitmq_detailed_queue_consumers{vhost=\"pipeline\"}) > 0`"
---

The most useful queue alert: **messages are arriving and nobody is
consuming them**. A deploy that broke the consumer, a worker pool scaled to
zero, a consumer stuck on a lock: they all look like this.

Two numbers per queue answer it, from the detailed endpoint:

- `rabbitmq_detailed_queue_messages_ready`: waiting for a consumer;
- `rabbitmq_detailed_queue_consumers`: subscribed consumers.

A third tells you whether the consumers are keeping up:
`rabbitmq_detailed_queue_consumer_utilisation`, the fraction of time the
queue could deliver to its consumers immediately. Near 1 is good. Low with
a backlog means consumers are slow, or their prefetch is too small for the
network round trip.

## Try it

Write a query listing the queues in `pipeline` that had ready messages in
the last 2 minutes and have **no** consumers. Then look at what it returns
before you turn it into an alert.

> [!NOTE]
> Every alert has a list of known exceptions. Write them down, or label the
> queues (a naming convention, a separate vhost) so the alert can exclude
> them.
