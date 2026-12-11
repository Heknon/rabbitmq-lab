---
title: Alerts worth waking up for
summary: Four alert rules that catch the incidents you've investigated, before a team channel does.
kind: task
minutes: 15
concepts: [key-metrics, connection-blocked, poison-messages]
assumes: [A cluster dashboard]
sources:
- "metric:rabbitmq_alarms_memory_used_watermark"
- "metric:rabbitmq_global_messages_unroutable_dropped_total"
tools: ["victoriametrics:grafana"]
checks:
- id: alarm
  type: backend
  backend: victoriametrics
  verify: grafana_alert_rule
  title: "A rule titled like \"resource alarm\" that fires on memory or disk alarms"
  title_contains: resource alarm
  expr_contains: [rabbitmq_alarms_]
- id: unroutable
  type: backend
  backend: victoriametrics
  verify: grafana_alert_rule
  title: "A rule titled like \"unroutable\" on dropped messages"
  title_contains: unroutable
  expr_contains: [unroutable_dropped]
- id: redelivery
  type: backend
  backend: victoriametrics
  verify: grafana_alert_rule
  title: "A rule titled like \"redelivery\" on the redelivery ratio"
  title_contains: redelivery
  expr_contains: [redelivered, delivered]
- id: no-consumers
  type: backend
  backend: victoriametrics
  verify: grafana_alert_rule
  title: "A rule titled like \"no consumers\" for queues with messages and no consumers"
  title_contains: no consumers
  expr_contains: [messages_ready, consumers]
hints:
- "Grafana: **Alerting → Alert rules → New alert rule**. Query in *Code* mode, then a *Threshold* expression, a folder and an evaluation group."
- "Resource alarm: `max(rabbitmq_alarms_memory_used_watermark) + max(rabbitmq_alarms_free_disk_space_watermark)`, above 0 for 1 m."
- "No consumers: `sum by (queue) (rabbitmq_detailed_queue_messages_ready) > 0 unless sum by (queue) (rabbitmq_detailed_queue_consumers) > 0`, for 10 m."
---

An alert should mean "a person needs to act now". For RabbitMQ, four cover
most of the incidents in this course:

| Alert | Expression idea | For | Why |
|---|---|---|---|
| **Resource alarm** | `rabbitmq_alarms_memory_used_watermark` or `..._free_disk_space_watermark` is 1 | 1 min | every publisher in the cluster is blocked |
| **Unroutable drops** | `rate(rabbitmq_global_messages_unroutable_dropped_total[5m]) > 0` | 5 min | messages are vanishing |
| **Redelivery storm** | redelivered / delivered above, say, 0.1 | 5 min | a poison loop or dying consumers |
| **No consumers** | ready messages > 0 and consumers = 0, per queue | 10 min | something stopped consuming |

Things that page people but shouldn't: CPU above 80% (a busy broker is fine),
a queue's depth above a fixed number (batch jobs), a single node restart
that the cluster rode out. Put those on the dashboard.

## Try it

Create the four rules in Grafana (**Alerting → Alert rules**), with titles
containing **resource alarm**, **unroutable**, **redelivery** and
**no consumers**. Save each one, then press **Verify**.

> [!TIP]
> Test an alert before you trust it: the incidents pack reproduces each of
> these. A rule that never fired in a drill may never fire for real.
