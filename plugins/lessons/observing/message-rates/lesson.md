---
title: Publish, deliver, ack and redeliver
summary: Read the broker's message flow as RED for a queueing system, and compute the redelivery ratio.
kind: query
minutes: 8
concepts: [key-metrics, broker-red-use]
assumes: [Aggregated and per-object metrics]
sources:
- "metric:rabbitmq_global_messages_redelivered_total"
- "metric:rabbitmq_global_messages_delivered_total"
query:
  backend: victoriametrics
  language: metricsql
  range_s: 900
  examples:
  - {label: The flow, query: 'sum(rate(rabbitmq_global_messages_received_total[1m])) / sum(rate(rabbitmq_global_messages_acknowledged_total[1m]))'}
  - {label: Deliveries by kind, query: 'sum(rate({__name__=~"rabbitmq_global_messages_delivered_.*_total"}[1m])) by (__name__)'}
checks:
- id: both
  type: query
  title: Divide redeliveries by deliveries, both as rates
  must_include: [redelivered, delivered, rate(]
  must_match:
  - {pattern: '/', message: "A ratio: redeliveries divided by deliveries."}
  mistakes:
  - {pattern: 'received_total', message: "Redeliveries happen on the delivery side; divide by deliveries, not publishes."}
- id: answer
  type: query
  title: The cluster's redelivery ratio over the last 5 minutes
  reference: 'sum(rate(rabbitmq_global_messages_redelivered_total[5m])) / sum(rate(rabbitmq_global_messages_delivered_total[5m]))'
  tolerance: 0.2
  expect:
    rows: {min: 1, max: 1}
  hint: "Sum each rate across nodes first, then divide: `sum(rate(a[5m])) / sum(rate(b[5m]))`."
  success: Close to zero when everything is healthy. A ratio that climbs is consumers failing and requeueing, or channels being closed under them.
hints:
- "`rabbitmq_global_messages_redelivered_total` counts deliveries flagged as redelivered."
- "Deliveries: `rabbitmq_global_messages_delivered_total`."
- "Answer: `sum(rate(rabbitmq_global_messages_redelivered_total[5m])) / sum(rate(rabbitmq_global_messages_delivered_total[5m]))`"
---

For an HTTP service you watch **R**ate, **E**rrors and **D**uration. For a
broker the same questions become:

| Question | Metric (cluster total: `sum(rate(...))`) |
|---|---|
| How much comes in? | `rabbitmq_global_messages_received_total` |
| How much goes out? | `rabbitmq_global_messages_delivered_total`, `..._acknowledged_total` |
| Is anything failing? | `..._redelivered_total`, `..._unroutable_dropped_total`, `..._dead_lettered_*_total` |
| Is it keeping up? | backlog: `rabbitmq_queue_messages_ready` growing (next lesson) |

In steady state, published ≈ delivered ≈ acked. When they diverge, the gap
is the story: deliveries above acks means consumers holding or failing;
publishes above deliveries means a growing backlog.

**Redeliveries** are the error signal. A message is redelivered when it was
delivered before and came back: a consumer `nack`ed it with `requeue=true`,
or its channel closed with the message unacked. A few during deploys are
normal; a steady ratio is a poison loop or a consumer that keeps dying.

## Try it

Write a query for the **redelivery ratio**: redeliveries per delivery across
the cluster, over the last 5 minutes.

> [!TIP]
> A ratio beats a raw rate for alerting: 50 redeliveries a second is alarming
> at 100 deliveries a second and noise at 50,000.
