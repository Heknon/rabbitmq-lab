---
title: A cluster dashboard
summary: "Build the on-call dashboard: traffic, failures, backlog and headroom, one screen."
kind: task
minutes: 15
concepts: [broker-red-use, key-metrics]
assumes: [Publish, deliver, ack and redeliver, Memory and descriptor headroom, Queues that are falling behind]
sources:
- "plugins/backends/victoriametrics/grafana/dashboards/rabbitmq-overview.json"
tools: ["victoriametrics:grafana", "victoriametrics:dashboards"]
checks:
- id: saved
  type: backend
  backend: victoriametrics
  verify: grafana_dashboard
  title: A saved dashboard titled "On call" with at least 5 panels
  title_contains: On call
  min_panels: 5
- id: traffic
  type: backend
  backend: victoriametrics
  verify: grafana_dashboard
  title: Panels for publish and deliver rates
  title_contains: On call
  panel_expr_contains: [rabbitmq_global_messages_received_total, rabbitmq_global_messages_delivered_total]
- id: failures
  type: backend
  backend: victoriametrics
  verify: grafana_dashboard
  title: A panel for redeliveries
  title_contains: On call
  panel_expr_contains: [redelivered]
- id: backlog
  type: backend
  backend: victoriametrics
  verify: grafana_dashboard
  title: A panel for the backlog (ready messages)
  title_contains: On call
  panel_expr_contains: [messages_ready]
- id: headroom
  type: backend
  backend: victoriametrics
  verify: grafana_dashboard
  title: A panel for memory headroom against the watermark
  title_contains: On call
  panel_expr_contains: [rabbitmq_resident_memory_limit_bytes]
hints:
- "In Grafana: **Dashboards → New → New dashboard → Add visualization**, pick the VictoriaMetrics data source, type the query in *Code* mode."
- "Reuse the queries from the previous lessons: publish and deliver rates, the redelivery ratio, ready messages by queue, memory used over limit."
- "Nothing is checked until you **Save dashboard** with a title containing \"On call\". The provisioned *RabbitMQ · cluster overview* has examples: open a panel's menu → *Edit*."
---

A dashboard is for the questions you'll ask again, at 3 a.m., in a hurry.
For a RabbitMQ cluster the on-call questions are few:

1. **Is traffic flowing?** Publish and deliver rates (and confirm/ack).
2. **Is anything failing?** Redeliveries, unroutable drops, dead-letters.
3. **Is it keeping up?** Ready messages per queue, consumers per queue.
4. **How close is it to stopping?** Memory against the watermark, free disk
   against its limit, file descriptors, alarms.

Put the answers top-left to bottom-right in that order, one panel each.
Resist the urge to graph all 300 metrics the endpoint offers: the
provisioned dashboard is already busier than an on-call screen should be.

## Try it

Build a dashboard in Grafana titled **On call** with at least five panels,
covering publish and deliver rates, redeliveries, ready messages, and memory
headroom. Save it, then press **Verify**.

> [!TIP]
> Use `[$__rate_interval]` instead of a fixed `[1m]` in panel queries:
> Grafana picks a window that's safe for the scrape interval and the
> zoom level.
