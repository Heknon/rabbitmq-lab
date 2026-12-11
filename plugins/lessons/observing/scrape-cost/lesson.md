---
title: When scraping hurts
summary: Add 5,000 idle queues to the cluster and measure what the per-object endpoint costs to scrape.
kind: experiment
minutes: 10
concepts: [prometheus-endpoints, management-stats]
assumes: [Aggregated and per-object metrics]
sources:
- "deploy/victoriametrics/scrape.yaml"
- "metric:scrape_duration_seconds"
tools: [victoriametrics:explore]
experiment:
  hypothesis: Scraping `/metrics/per-object` stays as cheap with thousands of queues as with a handful.
  steady_state:
    backend: victoriametrics
    query: max(scrape_duration_seconds{job="rabbitmq-per-object"})
    label: per-object scrape duration (s)
  baseline_s: 60
  inject:
    cluster:
      many_queues: {count: 5000}
  duration_s: 90
  recovery_s: 45
quiz:
  questions:
  - id: ratio
    kind: ratio
    prompt: How much longer did a `/metrics/per-object` scrape take with 5,000 extra queues?
    numerator: [100, 150]
    denominator: [10, 58]
    options:
    - {id: same, label: "About the same (under 1.5×)", max: 1.5}
    - {id: more, label: "Noticeably longer (1.5× to 5×)", min: 1.5, max: 5}
    - {id: lots, label: "Much longer (5× or more)", min: 5}
    explanation: Per-object output has a series for every metric of every queue, so it grows with the number of queues.
    hint: Compare the baseline plateau with the one after the queues appear.
  - id: aggregated
    prompt: "What happened to the plain `/metrics` (aggregated) scrape? Check `scrape_duration_seconds{job=\"rabbitmq\"}` and `scrape_samples_scraped` in Explore."
    options:
    - {id: flat, label: "Roughly unchanged: aggregated output has one series per metric per node, however many queues there are"}
    - {id: same, label: It grew just as much}
    - {id: failed, label: It started failing}
    answer: flat
    explanation: That's why aggregated is the default. Per-queue detail comes from `/metrics/detailed`, limited to the families and vhosts you need.
  - id: prod
    prompt: Your team's cluster has 30,000 queues and Prometheus scrapes `/metrics/per-object` every 15 s from all nodes. What's the risk?
    options:
    - {id: cost, label: "Scrapes that take seconds of node CPU each, millions of series in Prometheus, and timeouts that leave gaps exactly when the node is busy"}
    - {id: none, label: "None: metrics are read-only"}
    - {id: disk, label: It fills RabbitMQ's disk}
    answer: cost
    explanation: "Scrape aggregated `/metrics` for dashboards and alerts, and `/metrics/detailed` with `family=queue_coarse_metrics` (and a `vhost` filter) for per-queue depth. Reach for per-object only on demand."
---

The `/metrics/per-object` endpoint returns a series for every metric of
every queue, channel and connection. That's convenient on a laptop and
expensive on a production cluster.

This lab scrapes rmq1's `/metrics/per-object` every 15 s (and throws the
samples away, keeping only VictoriaMetrics' record of the scrape itself:
`scrape_duration_seconds` and `scrape_samples_scraped`).

When you press **Start experiment**, the lab records 60 s of baseline, then
**declares 5,000 idle queues** on rmq1 in a throwaway vhost, waits 90 s,
deletes them and watches the recovery. The chart plots how long each
per-object scrape takes.

> [!NOTE]
> Idle queues cost little else: some memory each, a little CPU for their
> stats. 5,000 is small next to what large clusters carry.
