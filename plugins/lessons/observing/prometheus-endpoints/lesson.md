---
title: Aggregated and per-object metrics
summary: The three Prometheus endpoints every node serves, and a first query for the cluster's publish rate.
kind: query
minutes: 8
concepts: [prometheus-endpoints, key-metrics]
assumes: []
sources:
- "target/plugins/rabbitmq_prometheus-3.13.7/ebin/rabbit_prometheus_handler.beam"
- "deploy/victoriametrics/scrape.yaml"
query:
  backend: victoriametrics
  language: metricsql
  range_s: 900
  examples:
  - {label: Messages published into each node, query: 'sum by (node) (rate(rabbitmq_global_messages_received_total[1m]))'}
  - {label: Ready messages per queue (detailed endpoint), query: 'sum by (queue) (rabbitmq_detailed_queue_messages_ready{vhost="pipeline"})'}
checks:
- id: counter
  type: query
  title: Use the global received counter with `rate()`
  must_include: [rabbitmq_global_messages_received_total, rate(]
  mistakes:
  - {pattern: 'rabbitmq_detailed_', message: "The detailed endpoint is scraped only for the `pipeline` vhost here; the global counters cover every vhost."}
  - {pattern: 'pipeline_published', message: "That's the application's own counter. Measure the broker: it sees every publisher, not just this one."}
- id: answer
  type: query
  title: Messages per second published into the whole cluster
  reference: 'sum(rate(rabbitmq_global_messages_received_total[1m]))'
  tolerance: 0.15
  expect:
    rows: {min: 1, max: 1}
  hint: "Each node reports what its own clients published. Rate each node's counter, then sum across nodes: `sum(rate(...[1m]))`."
  success: About 40 a second from the order publisher, plus whatever lessons are running.
hints:
- "Counters only go up. `rate(x[1m])` turns them into per-second rates."
- "The series has a `node` label. `sum(...)` with no `by` adds the nodes together."
- "Answer: `sum(rate(rabbitmq_global_messages_received_total[1m]))`"
---

Every node with the `rabbitmq_prometheus` plugin serves metrics on port
**15692**, in three flavours:

| Endpoint | What it returns | Cost |
|---|---|---|
| `/metrics` | **aggregated**: one series per metric per node (queue metrics summed over all queues) | small and constant, whatever the number of queues |
| `/metrics/detailed?family=...&vhost=...` | per-object series for the families and vhosts you ask for | proportional to what you select |
| `/metrics/per-object` | one series per queue, channel and connection, for every metric | grows with every object; can take seconds on a big cluster |

Aggregated is the default and the right base for dashboards and most
alerts. Ask the detailed endpoint for the few per-queue numbers you need
(depth, consumers) in the vhosts you care about. This lab scrapes:

```yaml
- job_name: rabbitmq             # /metrics, every node
- job_name: rabbitmq-detailed    # /metrics/detailed, family=queue_coarse_metrics,...
  params: {vhost: [pipeline]}    #   only the pipeline vhost
```

The `rabbitmq_global_*` counters count messages at the protocol level:
`received` (published into the node), `routed`, `delivered`, `acknowledged`,
`confirmed`, `redelivered`, `unroutable_dropped`. Every node reports its
own; the cluster total is their sum.

## Try it

Write a query that returns **one number**: messages per second published
into the cluster right now.

> [!NOTE]
> The management plugin's UI shows rates too, from a different statistics
> system. Prefer the Prometheus endpoint for dashboards: it doesn't depend
> on the management plugin's stats database.
