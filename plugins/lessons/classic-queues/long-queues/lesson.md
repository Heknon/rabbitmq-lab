---
title: Why queues should be short
summary: Find the deepest queue in the pipeline with one MetricsQL query, and learn why depth is a risk.
kind: query
minutes: 8
concepts: [long-queues, lazy-queues]
assumes: [A queue lives on one node]
query:
  backend: victoriametrics
  language: metricsql
  range_s: 900
  examples:
  - {label: Messages per queue right now, query: 'sum by (queue) (rabbitmq_detailed_queue_messages{vhost="pipeline"})'}
  - {label: Ready vs unacked for one queue, query: 'sum by (queue) (rabbitmq_detailed_queue_messages_ready{queue="reporting"})'}
checks:
- id: per-queue
  type: query
  title: One row per queue, from the per-queue metrics
  must_include: [queue, rabbitmq_detailed_queue_messages]
  expect:
    columns: [queue]
  mistakes:
  - {pattern: 'rabbitmq_queue_messages\b', message: "`rabbitmq_queue_messages` (no `detailed`) is aggregated per node: it has no `queue` label. The per-queue series come from the `/metrics/detailed` endpoint."}
- id: answer
  type: query
  title: The single deepest queue in the `pipeline` vhost, right now
  reference: 'topk(1, sum by (queue) (rabbitmq_detailed_queue_messages{vhost="pipeline"}))'
  expect:
    rows: {min: 1, max: 1}
  tolerance: 0.25
  hint: "Sum by `queue` (each queue is reported by its node), then keep the top one with `topk(1, ...)`."
  success: "That's `reporting`: a batch job that drains every 30 s, so its depth is a sawtooth. Short and bounded is fine; growing without bound is not."
hints:
- "`rabbitmq_detailed_queue_messages` has one series per queue, labelled `vhost` and `queue`."
- "`topk(1, expr)` keeps the series with the highest value."
- "Answer: `topk(1, sum by (queue) (rabbitmq_detailed_queue_messages{vhost=\"pipeline\"}))`"
sources:
- "target/plugins/rabbit-3.13.7/ebin/rabbit_classic_queue_store_v2.beam"
- "metric:rabbitmq_queue_messages_bytes"
- "metric:rabbitmq_queue_messages_paged_out"
---

RabbitMQ is happiest when queues are **short**: messages arrive and are
consumed soon after. A long queue isn't a database, and it costs you:

- **Memory and disk.** Every message has an index entry, and messages that
  don't fit in memory are paged to disk and read back later: more I/O on the
  node that hosts the queue.
- **Restarts.** A node rebuilds every queue's index when it starts; millions
  of messages make the restart take minutes.
- **Mirroring.** A new or restarted mirror must **synchronise**, copying the
  whole queue, while the queue blocks (next module).
- **Latency.** A message at the back of a queue of a million waits for the
  million ahead of it.

So the first question on call is often "which queue is long, and is it
growing?" The per-queue metrics answer it. This lab scrapes them from each
node's `/metrics/detailed` endpoint for the `pipeline` vhost:

```promql
sum by (queue) (rabbitmq_detailed_queue_messages{vhost="pipeline"})
```

## Try it

Write a query that returns **only the deepest queue** in the `pipeline`
vhost right now, with its depth. Run it a few times over a minute and watch
it change.

> [!TIP]
> For alerting, depth alone is noisy. "Depth is above N **and** has grown
> for 10 minutes" (`deriv(...[10m]) > 0`) catches a consumer that's down
> without paging you for every batch job.
