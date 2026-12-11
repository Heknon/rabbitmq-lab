---
title: Finding messages that vanish
summary: Orders are being published and confirmed, yet some never reach any queue. Find where they disappear.
kind: query
minutes: 8
concepts: [unroutable, key-metrics]
assumes: [Publish, deliver, ack and redeliver]
sources:
- "metric:rabbitmq_global_messages_unroutable_dropped_total"
- "metric:rabbitmq_channel_messages_unroutable_dropped_total"
scenario:
  note: This lesson changed the order publisher.
  chaos:
    orders: {mandatory: false, routing_key: "order.cancelled.{region}"}
query:
  backend: victoriametrics
  language: metricsql
  range_s: 900
  examples:
  - {label: Routed vs received, query: 'sum(rate(rabbitmq_global_messages_routed_total[1m])) / sum(rate(rabbitmq_global_messages_received_total[1m]))'}
  - {label: Returned to publishers, query: 'sum(rate(rabbitmq_global_messages_unroutable_returned_total[1m]))'}
checks:
- id: metric
  type: query
  title: Use the unroutable-dropped counter
  must_include: [unroutable_dropped, rate(]
  mistakes:
  - {pattern: 'unroutable_returned', message: "Returned messages went back to a publisher that set `mandatory`. These ones were never returned to anyone."}
- id: answer
  type: query
  title: Messages dropped as unroutable per second, on each node
  reference: 'sum by (node) (rate(rabbitmq_global_messages_unroutable_dropped_total[2m]))'
  tolerance: 0.25
  expect:
    top: {node: rmq1}
    value: {gt: 5}
  hint: "Group by `node`: the drop is counted on the node the publisher is connected to."
  success: "rmq1 drops tens of orders a second. The publisher sends `order.cancelled.<region>`, which no binding matches, without `mandatory`, so the broker confirms and discards them. A publisher with confirms is not protected from this."
hints:
- "A message that matches no binding is *unroutable*. With `mandatory=false` it's dropped and counted."
- "`rabbitmq_global_messages_unroutable_dropped_total` has a `node` label."
- "Answer: `sum by (node) (rate(rabbitmq_global_messages_unroutable_dropped_total[2m]))`"
---

Some lost messages leave no trace in the application: the publisher got a
confirm, no error was raised, no consumer ever saw the message. The usual
culprit is **routing**: the message matched no binding, so it went nowhere.

What happens to an unroutable message depends on the publisher:

| Publisher sets | Broker does | Counted as |
|---|---|---|
| `mandatory=true` | returns it (`basic.return`) before the confirm | `unroutable_returned` |
| `mandatory=false` (the default) | drops it, and still confirms | `unroutable_dropped` |
| an alternate exchange on the exchange | routes it there instead | routed normally |

**This lesson has changed the order publisher**: it now publishes some
routing keys without `mandatory`. Nothing in the pipeline errors.

## Try it

Write a query showing, **per node**, how many messages per second are being
dropped as unroutable. Which node is it, and why that one?

> [!TIP]
> `unroutable_dropped` deserves an alert on every production cluster: it
> should be zero, and when it isn't, someone's messages are vanishing.
