---
title: The cost of statistics
summary: The management plugin's stats, the Prometheus plugin's metrics, and when each costs you.
kind: quiz
minutes: 6
concepts: [management-stats, prometheus-endpoints]
assumes: [Aggregated and per-object metrics]
sources:
- "target/plugins/rabbit-3.13.7/priv/schema/rabbit.schema#collect_statistics_interval"
- "deploy/rabbitmq/rabbitmq.conf"
quiz:
  questions:
  - id: where
    prompt: Where do the management UI's message rates and queue counts come from?
    options:
    - {id: stats, label: "Each node's management agent collects stats events from channels, queues and connections every `collect_statistics_interval` (5 s by default) and keeps them in memory on that node; the API aggregates them on request"}
    - {id: prom, label: From the Prometheus plugin's `/metrics` endpoint}
    - {id: disk, label: From a statistics database on disk}
    answer: stats
    explanation: "This lab sets `collect_statistics_interval = 1000` (1 s) so short lesson runs show up quickly. That's five times the default work."
  - id: cost
    prompt: On a cluster with 20,000 queues and 5,000 connections, what does the management stats system cost?
    options:
    - {id: real, label: "Memory and CPU on every node, growing with the number of objects; the API's `/api/queues` call can take seconds and allocate a lot"}
    - {id: none, label: Nothing measurable}
    - {id: oneoff, label: Only disk space}
    answer: real
    explanation: "`rabbitmq-diagnostics memory_breakdown` shows it as `mgmt_db`. Dashboards that poll `/api/queues` every few seconds make it worse."
  - id: disable
    prompt: Some large clusters set `management_agent.disable_metrics_collector = true`. What do they give up?
    options:
    - {id: ui, label: "Rates and counts in the management UI and HTTP API; Prometheus metrics keep working, and the UI still manages topology"}
    - {id: prom, label: The Prometheus metrics too}
    - {id: all, label: The management UI entirely}
    answer: ui
    explanation: The Prometheus plugin reads core metrics directly, not the management stats. That's why the docs recommend Prometheus for monitoring and the UI for managing.
  - id: interval
    prompt: A team lowers `collect_statistics_interval` from 5000 to 500 ms "for better graphs". What happens?
    options:
    - {id: tenx, label: "Every channel, queue and connection emits stats ten times as often: more CPU and memory on every node, for graphs nobody reads at that resolution"}
    - {id: better, label: Better graphs at no cost}
    - {id: prom, label: Prometheus scrapes become ten times faster}
    answer: tenx
    explanation: Leave it at the default in production. Use Prometheus with a sensible scrape interval for resolution.
  - id: tool
    prompt: Which tool answers "which queue is backing up right now" most cheaply on a big cluster?
    options:
    - {id: detailed, label: "Prometheus `/metrics/detailed?family=queue_coarse_metrics` (optionally per vhost), or `rabbitmqctl list_queues name messages` on demand"}
    - {id: perobj, label: "`/metrics/per-object` every 5 s"}
    - {id: api, label: "Polling `/api/queues` every second"}
    answer: detailed
    explanation: Ask for exactly the numbers you need. `queue_coarse_metrics` has depth (ready, unacked) per queue and little else.
---

Two systems measure a RabbitMQ node:

- the **management plugin's statistics**: what the management UI and the
  HTTP API (`/api/queues`, `/api/overview`) show;
- the **Prometheus plugin**: the `/metrics` endpoints you've been querying.

They overlap but are built differently, and on a big cluster the
difference matters. Answer the questions; the explanations carry the
details.
